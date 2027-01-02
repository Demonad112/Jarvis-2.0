//! `jarvis dev` and the folder it was typed in, on the way to the window that is
//! there. A second start can only knock (once.rs), so it leaves the folder in a
//! small file first. Whoever could write that file could start `jarvis dev` too,
//! and all it does is name a folder to the core.

use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::time::Duration;
use std::{env, fs};

use crate::places;

/// What was left longer ago was meant for a window that is gone.
const FRESH: Duration = Duration::from_secs(60);

/// The folder, when the program was started for Development: the one that
/// cli/commands/development.py names, "" when it does not know it, and for a
/// start by hand the folder of the terminal. None for every other start.
pub fn asked(arguments: &[OsString]) -> Option<String> {
    if arguments.first()? != "dev" {
        return None;
    }
    let named = arguments.get(1).cloned();
    let folder = named.or_else(|| env::current_dir().ok().map(PathBuf::into_os_string));
    Some(
        folder
            .and_then(|folder| folder.into_string().ok())
            .unwrap_or_default(),
    )
}

fn file() -> Option<PathBuf> {
    places::folder().map(|folder| folder.join("window-development.txt"))
}

/// For the window that is there, before it is called.
pub fn leave(folder: &str) {
    if let Some(file) = file() {
        leave_in(&file, folder);
    }
}

fn leave_in(file: &Path, folder: &str) {
    let kept = file.parent().map_or(Ok(()), fs::create_dir_all);
    if let Err(error) = kept.and_then(|()| fs::write(file, folder)) {
        // The window still comes forward.
        eprintln!("the folder was not handed over: {error}");
    }
}

/// What was left, once. None after an ordinary start.
pub fn take() -> Option<String> {
    take_from(&file()?)
}

fn take_from(file: &Path) -> Option<String> {
    let written = fs::metadata(file).ok()?.modified().ok();
    let folder = fs::read_to_string(file).ok();
    let _ = fs::remove_file(file);
    // A clock that was set back makes it neither old nor new.
    let old = written.and_then(|written| written.elapsed().ok());
    folder.filter(|_| old.is_none_or(|old| old < FRESH))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn given(arguments: &[&str]) -> Option<String> {
        let arguments: Vec<_> = arguments.iter().map(OsString::from).collect();
        asked(&arguments)
    }

    #[test]
    fn only_dev_is_a_start_for_development() {
        for other in [&[][..], &["clap", "start"], &["--try-core"], &["develop"]] {
            assert_eq!(given(other), None, "{other:?}");
        }
        for folder in ["C:\\Sites\\R&D 100%", "D:\\Работа\\oʻyin", ""] {
            assert_eq!(given(&["dev", folder]).as_deref(), Some(folder));
        }
        let here = env::current_dir().unwrap();
        assert_eq!(given(&["dev"]).as_deref(), here.to_str());
    }

    #[test]
    fn a_folder_is_handed_over_once_and_not_kept_for_long() {
        let folder = env::temp_dir().join(format!("jarvis-dev-{}", std::process::id()));
        let file = folder.join("window-development.txt");
        assert_eq!(take_from(&file), None);
        leave_in(&file, "C:\\one");
        leave_in(&file, "C:\\two & 100%");
        assert_eq!(take_from(&file).as_deref(), Some("C:\\two & 100%"));
        assert_eq!(take_from(&file), None);
        leave_in(&file, "C:\\late");
        let before = std::time::SystemTime::now() - FRESH * 2;
        let opened = fs::File::options().write(true).open(&file).unwrap();
        opened.set_modified(before).unwrap();
        drop(opened);
        assert_eq!(take_from(&file), None);
        assert!(!file.exists());
        fs::remove_dir_all(folder).unwrap();
    }
}
