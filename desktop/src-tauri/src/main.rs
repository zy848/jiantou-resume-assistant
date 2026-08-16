use std::{process::{Child, Command, Stdio}, sync::Mutex};

use tauri::{Manager, RunEvent};

struct SidecarState(Mutex<Option<Child>>);

fn main() {
    let app = tauri::Builder::default()
        .setup(|app| {
            let data_dir = app.path().app_data_dir()?;
            std::fs::create_dir_all(&data_dir)?;
            let executable_dir = std::env::current_exe()?
                .parent()
                .ok_or("无法定位 App 可执行目录")?
                .to_path_buf();
            let child = Command::new(executable_dir.join("resume-assistant-sidecar"))
                .env("RESUME_ASSISTANT_PROFILE", data_dir.join("profile.json"))
                .env("RESUME_ASSISTANT_DB", data_dir.join("resume_assistant.db"))
                .env("RESUME_ASSISTANT_PARENT_PID", std::process::id().to_string())
                .env("PYTHONUNBUFFERED", "1")
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()?;
            app.manage(SidecarState(Mutex::new(Some(child))));
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("无法启动简投桌面应用");

    app.run(|app_handle, event| {
        if matches!(event, RunEvent::Exit | RunEvent::ExitRequested { .. }) {
            if let Some(state) = app_handle.try_state::<SidecarState>() {
                if let Ok(mut guard) = state.0.lock() {
                    if let Some(mut child) = guard.take() {
                        let _ = child.kill();
                    }
                }
            }
        }
    });
}
