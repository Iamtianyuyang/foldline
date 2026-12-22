//! Bounded, process-local registries for uploads and local volume selections.
use super::expired;
use super::{cleanup_busy, uid};
use crate::domain::catalog::check_id;
use crate::error::{Error, Result};
use axum::http::StatusCode;
use std::{collections::HashMap, sync::Arc, time::Duration};
use tokio::time::timeout;
use tokio::{
    sync::{Mutex, OwnedMutexGuard, OwnedSemaphorePermit, Semaphore, watch},
    time::{Instant, sleep_until},
};

pub(crate) struct Pending<T> {
    file: Arc<Mutex<T>>,
    expires: Instant,
    // Removing this entry wakes both the expiry timer and any in-flight confirmation.
    removed: watch::Sender<()>,
    _slot: OwnedSemaphorePermit,
}

// Uploads and local selections have separate namespaces, capacities and lifetimes.
// A single registry owns the cancellation / publication ordering for both workflows.
pub(crate) struct Selections<T> {
    pub(crate) entries: Arc<Mutex<HashMap<String, Pending<T>>>>,
    pub(crate) slots: Arc<Semaphore>,
    lifetime: Duration,
}

impl<T: Send + 'static> Selections<T> {
    pub(crate) fn new(capacity: usize, lifetime: Duration) -> Self {
        Self {
            entries: Arc::default(),
            slots: Arc::new(Semaphore::new(capacity)),
            lifetime,
        }
    }

    pub(crate) fn reserve(&self) -> Result<OwnedSemaphorePermit> {
        self.slots.clone().try_acquire_owned().map_err(|_| {
            Error(
                StatusCode::TOO_MANY_REQUESTS,
                "待选文件已满，请先确认或取消一个文件".into(),
            )
        })
    }

    pub(crate) async fn insert(&self, file: T, slot: OwnedSemaphorePermit) -> String {
        let token = uid();
        let expires = Instant::now() + self.lifetime;
        let (removed, mut cancelled) = watch::channel(());
        self.entries.lock().await.insert(
            token.clone(),
            Pending {
                file: Arc::new(Mutex::new(file)),
                expires,
                removed,
                _slot: slot,
            },
        );
        // A timer must not keep the workspace or temporary files alive after shutdown.
        let entries = Arc::downgrade(&self.entries);
        let key = token.clone();
        tokio::spawn(async move {
            tokio::select! {
                _ = cancelled.changed() => {}
                _ = sleep_until(expires) => {
                    if let Some(entries) = entries.upgrade() {
                        let expired = entries.lock().await.remove(&key);
                        drop(expired);
                    }
                }
            }
        });
        token
    }

    pub(crate) async fn acquire(
        &self,
        token: &str,
    ) -> Result<(OwnedMutexGuard<T>, watch::Receiver<()>)> {
        check_id(token)?;
        let entries = self.entries.lock().await;
        let entry = entries
            .get(token)
            .filter(|p| p.expires > Instant::now())
            .ok_or_else(expired)?;
        let file = entry
            .file
            .clone()
            .try_lock_owned()
            .map_err(|_| Error(StatusCode::CONFLICT, "该文件正在读取，请勿重复提交".into()))?;
        Ok((file, entry.removed.subscribe()))
    }

    pub(crate) async fn cancel(&self, token: &str) -> Result<OwnedMutexGuard<T>> {
        check_id(token)?;
        let entry = self
            .entries
            .lock()
            .await
            .remove(token)
            .ok_or_else(expired)?;
        // Wake any pending request, then wait outside the registry lock for its cleanup.
        drop(entry.removed);
        timeout(Duration::from_secs(3), entry.file.lock_owned())
            .await
            .map_err(|_| cleanup_busy())
    }

    // No await between checking the live token, running the final operation (a source
    // check and/or a same-volume rename), and consuming a successful import.
    pub(crate) async fn finish<R>(
        &self,
        token: &str,
        consume: bool,
        action: impl FnOnce() -> Result<R>,
    ) -> Result<R> {
        let mut entries = self.entries.lock().await;
        entries
            .get(token)
            .filter(|p| p.expires > Instant::now())
            .ok_or_else(expired)?;
        let result = action()?;
        if consume {
            entries.remove(token);
        }
        Ok(result)
    }
}
