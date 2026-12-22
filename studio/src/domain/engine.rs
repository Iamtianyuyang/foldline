//! A bounded, cancellation-safe queue for the non-thread-safe plotting backend.
use crate::error::{Error, Result};
use axum::http::StatusCode;
use serde_json::Value;
use std::{path::PathBuf, process::Stdio, time::Duration};
use tokio::{
    io::{AsyncBufReadExt, AsyncWriteExt, BufReader},
    process::{Child, ChildStdout, Command},
    sync::{Mutex, Semaphore},
    time::timeout,
};

struct Worker {
    child: Child,
    stdout: BufReader<ChildStdout>,
    processed: usize,
}

// On Windows kill_on_drop only initiates termination. While Python still maps an input,
// the request's TempDir cannot unlink it. Reap before unwinding the surrounding request,
// including when a client disconnects and no asynchronous cleanup can be awaited.
#[cfg(windows)]
impl Drop for Worker {
    fn drop(&mut self) {
        use windows_sys::Win32::{
            Foundation::WAIT_OBJECT_0, System::Threading::WaitForSingleObject,
        };

        if self.child.start_kill().is_err() {
            return;
        }
        let Some(handle) = self.child.raw_handle() else {
            return;
        };
        // SAFETY: self owns the process handle and keeps it open throughout this bounded wait.
        let status = crate::blocking_cleanup(|| unsafe { WaitForSingleObject(handle, 2_000) });
        if status != WAIT_OBJECT_0 {
            eprintln!("绘图进程未确认退出，工作区可能存在临时文件");
        }
    }
}

pub struct Engine {
    python: PathBuf,
    config_dir: PathBuf,
    active: Mutex<Option<Worker>>,
    slots: Semaphore,
}

impl Engine {
    pub fn new(python: PathBuf, config_dir: PathBuf) -> Self {
        Self {
            python,
            config_dir,
            active: Mutex::new(None),
            slots: Semaphore::new(6),
        }
    }
    fn start(&self) -> Result<Worker> {
        let mut cmd = Command::new(&self.python);
        // On Windows a process holds its working directory open until shutdown.
        // Never keep a user workspace locked after the server's pipes close.
        if let Some(dir) = self.python.parent().filter(|p| p.is_absolute()) {
            cmd.current_dir(dir);
        }
        cmd.args([
            "-I",
            "-B",
            "-X",
            "utf8",
            "-u",
            "-m",
            "geophysics_forward_plotting.studio.worker",
        ])
        .env_remove("MATPLOTLIBRC")
        .env("MPLCONFIGDIR", &self.config_dir)
        .env("MPLBACKEND", "Agg")
        .env("OPENBLAS_NUM_THREADS", "1")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit())
        .kill_on_drop(true);
        #[cfg(windows)]
        cmd.creation_flags(0x08000000);
        let mut child = cmd.spawn().map_err(|e| {
            eprintln!("worker launch failed: {e}");
            Error::engine("无法启动科学绘图引擎，请检查 GFP_PYTHON 与 studio 依赖")
        })?;
        let stdout = BufReader::new(child.stdout.take().expect("piped stdout"));
        Ok(Worker {
            child,
            stdout,
            processed: 0,
        })
    }
    pub async fn call(&self, msg: Value) -> Result<Value> {
        let _slot = self.slots.try_acquire().map_err(|_| {
            Error(
                StatusCode::TOO_MANY_REQUESTS,
                "绘图队列已满，请稍后重试".into(),
            )
        })?;
        let mut slot = timeout(Duration::from_secs(90), self.active.lock())
            .await
            .map_err(|_| Error(StatusCode::SERVICE_UNAVAILABLE, "排队超时".into()))?;
        // Never return a half-read worker to the pool on timeout, crash or client disconnect.
        let mut worker = match slot.take() {
            Some(w) => w,
            None => self.start()?,
        };
        let mut input = serde_json::to_vec(&msg)?;
        input.push(b'\n');
        let action = async {
            let stdin = worker.child.stdin.as_mut().expect("piped stdin");
            stdin.write_all(&input).await?;
            stdin.flush().await?;
            let mut buffer = String::new();
            worker.stdout.read_line(&mut buffer).await?;
            Ok::<_, std::io::Error>(buffer)
        };
        let seconds = match msg["op"].as_str() {
            Some("probe" | "inspect" | "slice") => 300,
            _ => 120,
        };
        let reply = timeout(Duration::from_secs(seconds), action)
            .await
            .map_err(|_| {
                Error(
                    StatusCode::GATEWAY_TIMEOUT,
                    "计算超时，已终止本次操作，请缩小数据规模".into(),
                )
            })?
            .map_err(|e| Error::engine(format!("绘图进程通信失败 · {e}")))?;
        let response: Value = serde_json::from_str(&reply).map_err(|_| {
            Error::engine("绘图进程退出或返回无效结果。请运行 gfp-studio doctor 检查依赖")
        })?;
        if response.get("result").is_some()
            && (response["version"] != crate::release_version()
                || response["catalog_size"] != crate::domain::catalog::SPECS.len())
        {
            return Err(Error::engine(
                "工作台与绘图引擎版本不一致，请使用随包运行时或重新同步依赖",
            ));
        }
        worker.processed += 1;
        if worker.processed < 80 && response.get("failure").is_none() {
            *slot = Some(worker)
        }
        if let Some(err) = response["error"].as_str() {
            return Err(Error::invalid(err));
        }
        response
            .get("result")
            .cloned()
            .ok_or_else(|| Error::engine("绘图进程异常，详情请查看日志"))
    }
}

// Use this test binary as a process that really holds a Windows file lock. The default
// current-thread test runtime also exercises the path where block_in_place would panic.
#[cfg(all(test, windows))]
#[tokio::test]
async fn dropping_worker_releases_locked_input() {
    use std::os::windows::fs::OpenOptionsExt;
    const LOCK_INPUT: &str = "FOLDLINE_TEST_WORKER_LOCK_INPUT";
    if let Some(path) = std::env::var_os(LOCK_INPUT) {
        let _file = std::fs::OpenOptions::new()
            .read(true)
            .share_mode(0)
            .open(path)
            .unwrap();
        println!("input locked");
        std::io::stdin().read_line(&mut String::new()).unwrap();
        return;
    }

    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("input.npy");
    std::fs::write(&path, b"test").unwrap();
    let mut child = Command::new(std::env::current_exe().unwrap())
        .args([
            "--exact",
            "domain::engine::dropping_worker_releases_locked_input",
            "--nocapture",
        ])
        .env(LOCK_INPUT, &path)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .creation_flags(0x08000000)
        .kill_on_drop(true)
        .spawn()
        .unwrap();
    let mut worker = Worker {
        stdout: BufReader::new(child.stdout.take().unwrap()),
        child,
        processed: 0,
    };
    timeout(Duration::from_secs(5), async {
        let mut output = String::new();
        while !output.contains("input locked") {
            assert_ne!(worker.stdout.read_line(&mut output).await.unwrap(), 0);
        }
    })
    .await
    .unwrap();
    assert!(std::fs::remove_file(&path).is_err());
    drop(worker);
    std::fs::remove_file(&path).unwrap();
}
