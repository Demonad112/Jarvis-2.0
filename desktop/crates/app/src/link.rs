//! Keeps the core running and connected, away from the window's thread.

use std::collections::HashMap;
use std::fs::File;
use std::path::{Path, PathBuf};
use std::sync::mpsc::{Receiver, RecvTimeoutError, Sender, channel};
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant};

use jarvis_protocol::{
    Client, Command, CoreProcess, ErrorCode, Event, Events, Launch, Problem, Received, Resume,
    State,
};

use crate::update::News;

/// What the window learns.
#[derive(Debug, Clone, PartialEq)]
pub enum Update {
    Event(Event),
    /// The core did not do this.
    Refused(Command, Problem),
    /// The person's words that no core took, or that one ended without an answer
    /// to. Never sent again by itself: it may have acted on them.
    Unsent(Command),
    Starting,
    Stopped(Reason),
    /// The core gives no sign of life, or gives one again.
    Quiet(bool),
    /// It was ended because it stayed silent, and runs again.
    StartedAgain,
    /// The person told JARVIS to go, and it went.
    Left,
    /// About a newer version of the program, from update.rs.
    Version(News),
    /// JARVIS was started once more: this window is the one to be seen.
    Called,
    /// The same with `jarvis dev`, in this folder; "" when it is not known.
    Development(String),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Reason {
    /// There is no JARVIS beside this program.
    NotFound,
    /// No model or key has been chosen yet.
    NotSetUp,
    /// Another JARVIS uses this profile.
    AlreadyRunning,
    /// It keeps failing, or was closed.
    Failed,
}

enum Input {
    Command(Command),
    Received(Received),
    Lost,
    Quit,
}

#[derive(Clone)]
pub struct Link(Sender<Input>);

impl Link {
    pub fn send(&self, command: Command) {
        // The other end is only gone while the program closes.
        let _ = self.0.send(Input::Command(command));
    }

    /// Without a core: what is sent comes out of the returned function.
    #[cfg(test)]
    pub fn unconnected() -> (Link, impl Fn() -> Vec<Command>) {
        let (sender, inputs) = channel();
        let sent = move || {
            let commands = inputs.try_iter().filter_map(|input| match input {
                Input::Command(command) => Some(command),
                _ => None,
            });
            commands.collect()
        };
        (Link(sender), sent)
    }

    pub fn quit(&self) {
        let _ = self.0.send(Input::Quit);
    }
}

/// How often a core that fails at once is started again.
const ATTEMPTS: u32 = 3;
const START_PATIENCE: Duration = Duration::from_secs(60);
const STOP_PATIENCE: Duration = Duration::from_secs(10);
const RETRY_AFTER: Duration = Duration::from_millis(200);

#[derive(Debug, Clone, Copy)]
pub struct Times {
    /// Without a sign of life for this long the person is told,
    quiet: Duration,
    /// and for this long the core is ended and started again.
    dead: Duration,
    /// A pause of the window's own clock this long means the computer slept.
    jump: Duration,
    tick: Duration,
    /// A core that answered for this long did not fail at once.
    steady: Duration,
    /// After `ATTEMPTS` failures, how long until the next try.
    retry: Duration,
    /// What a silent core gets to end by itself before it is ended.
    grace: Duration,
}

impl Default for Times {
    fn default() -> Times {
        Times {
            quiet: Duration::from_secs(20),
            dead: Duration::from_secs(40),
            jump: Duration::from_secs(10),
            tick: Duration::from_secs(1),
            steady: START_PATIENCE,
            retry: Duration::from_secs(300),
            grace: Duration::from_secs(2),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Health {
    Fine,
    Quiet,
    Dead,
}

/// Judges the core by its signs of life. A core that never gave one, as while
/// it starts or an older one, is not judged.
struct Pulse {
    /// The silence is counted from here.
    since: Option<Instant>,
    looked: Instant,
}

impl Pulse {
    fn new(now: Instant) -> Pulse {
        Pulse {
            since: None,
            looked: now,
        }
    }

    fn beat(&mut self, now: Instant) {
        self.since = Some(now);
    }

    fn forget(&mut self) {
        self.since = None;
    }

    /// `waiting`: a question of the core waits for the person.
    fn check(&mut self, now: Instant, waiting: bool, times: &Times) -> Health {
        let slept = now.duration_since(self.looked) > times.jump;
        self.looked = now;
        let Some(since) = self.since.as_mut() else {
            return Health::Fine;
        };
        if slept || waiting {
            *since = now;
        }
        match now.duration_since(*since) {
            silent if silent >= times.dead => Health::Dead,
            silent if silent >= times.quiet => Health::Quiet,
            _ => Health::Fine,
        }
    }
}

/// Starts working at once. The thread ends after `quit`, when the core has.
pub fn start(updates: async_channel::Sender<Update>) -> (Link, JoinHandle<()>) {
    start_with(updates, find_core, Times::default())
}

/// What the next core has to know of the last one.
#[derive(Default)]
struct Memory {
    resume: Resume,
    /// The last one was ended because it stayed silent.
    frozen: bool,
    /// The last one stopped without being asked to.
    broke: bool,
}

impl Memory {
    fn learn(&mut self, event: &Event) {
        match event {
            Event::Snapshot {
                chat_id,
                muted,
                state,
                ..
            } => {
                self.resume.chat.clone_from(chat_id);
                self.resume.muted = *muted;
                self.resume.locked = *state == State::Locked;
            }
            Event::ChatOpened { chat_id, .. } => self.resume.chat.clone_from(chat_id),
            Event::MutedChanged { muted } => self.resume.muted = *muted,
            Event::StateChanged { state } => self.resume.locked = *state == State::Locked,
            _ => {}
        }
    }
}

fn start_with(
    updates: async_channel::Sender<Update>,
    find: impl Fn() -> Option<Launch> + Send + 'static,
    times: Times,
) -> (Link, JoinHandle<()>) {
    let (sender, inputs) = channel();
    let link = Link(sender.clone());
    let worker = thread::spawn(move || {
        let mut failures = 0;
        let mut memory = Memory::default();
        loop {
            let _ = updates.send_blocking(Update::Starting);
            let began = Instant::now();
            match serve(&updates, &sender, &inputs, find(), &times, &mut memory) {
                End::Quit => return,
                End::Left => {
                    let _ = updates.send_blocking(Update::Left);
                    return;
                }
                End::Stopped(Reason::Failed, lasted) => {
                    memory.broke = true;
                    // A silent core only counts for as long as it answered.
                    let lasted = lasted.unwrap_or_else(|| began.elapsed());
                    failures = if lasted > times.steady {
                        1
                    } else {
                        failures + 1
                    };
                    if failures < ATTEMPTS {
                        thread::sleep(Duration::from_secs(1).min(times.retry));
                        continue;
                    }
                    let _ = updates.send_blocking(Update::Stopped(Reason::Failed));
                    match wait_for_restart(&updates, &inputs, Some(times.retry)) {
                        Wait::Quit => return,
                        Wait::Asked => failures = 0,
                        Wait::Due => {}
                    }
                }
                End::Stopped(reason, _) => {
                    let _ = updates.send_blocking(Update::Stopped(reason));
                    if matches!(wait_for_restart(&updates, &inputs, None), Wait::Quit) {
                        return;
                    }
                    failures = 0;
                }
            }
        }
    });
    (link, worker)
}

enum Wait {
    Asked,
    Due,
    Quit,
}

/// What the person wrote, which must not vanish with a core.
fn holds_words(command: &Command) -> bool {
    matches!(command, Command::Send { .. } | Command::GiveFiles { .. })
}

/// What a core never answered, in the order it was sent.
fn unanswered(sent: HashMap<i64, Command>) -> Vec<Command> {
    let mut sent: Vec<_> = sent.into_iter().collect();
    sent.sort_by_key(|(id, _)| *id);
    let commands = sent.into_iter().map(|(_, command)| command);
    commands.filter(holds_words).collect()
}

/// Any request of the person is a reason to try again, and so is the time. Words
/// go back to the person, for it is not known whether the next try succeeds.
fn wait_for_restart(
    updates: &async_channel::Sender<Update>,
    inputs: &Receiver<Input>,
    after: Option<Duration>,
) -> Wait {
    let due = after.map(|after| Instant::now() + after);
    loop {
        let input = match due {
            Some(due) => inputs.recv_timeout(due.saturating_duration_since(Instant::now())),
            None => inputs.recv().map_err(|_| RecvTimeoutError::Disconnected),
        };
        match input {
            Ok(Input::Command(command)) => {
                if holds_words(&command) {
                    let _ = updates.send_blocking(Update::Unsent(command));
                }
                return Wait::Asked;
            }
            Ok(Input::Quit) | Err(RecvTimeoutError::Disconnected) => return Wait::Quit,
            Err(RecvTimeoutError::Timeout) => return Wait::Due,
            Ok(_) => {}
        }
    }
}

enum End {
    Quit,
    Left,
    /// The time is how long a silent core had answered.
    Stopped(Reason, Option<Duration>),
}

fn serve(
    updates: &async_channel::Sender<Update>,
    sender: &Sender<Input>,
    inputs: &Receiver<Input>,
    launch: Option<Launch>,
    times: &Times,
    memory: &mut Memory,
) -> End {
    let Some(launch) = launch else {
        return End::Stopped(Reason::NotFound, None);
    };
    let resume = (memory.broke && !memory.resume.chat.is_empty()).then_some(&memory.resume);
    let Ok(mut core) = CoreProcess::start_resuming(launch, resume) else {
        return End::Stopped(Reason::NotFound, None);
    };
    let began = Instant::now();
    let (endpoint, secret) = (core.endpoint.clone(), core.secret.clone());
    let connected = Client::connect(&endpoint, &secret, START_PATIENCE, || {
        core.ended().is_none()
    });
    let Ok((mut client, events)) = connected else {
        return End::Stopped(why(&mut core), None);
    };
    let reader = forward(events, sender.clone());

    let mut sent = HashMap::new();
    let mut end = End::Stopped(Reason::Failed, None);
    let mut pulse = Pulse::new(Instant::now());
    let mut answered = None;
    let mut asked: Option<String> = None;
    let mut quiet = false;
    let mut frozen = false;
    loop {
        let input = match inputs.recv_timeout(times.tick) {
            Ok(input) => Some(input),
            Err(RecvTimeoutError::Timeout) => None,
            Err(RecvTimeoutError::Disconnected) => break,
        };
        match input {
            None => {}
            Some(Input::Command(command)) => match client.send(&command) {
                Ok(id) => {
                    if matches!(
                        command,
                        Command::ApproveQuestion { .. } | Command::CancelQuestion { .. }
                    ) {
                        asked = None;
                    }
                    sent.insert(id, command);
                }
                Err(_) => {
                    // `Lost` follows; the request must not vanish with it.
                    let _ = sender.send(Input::Command(command));
                    thread::sleep(Duration::from_millis(20));
                }
            },
            Some(Input::Received(Received::Event(Event::Alive {}))) => {
                pulse.beat(Instant::now());
                answered = Some(began.elapsed());
            }
            Some(Input::Received(Received::Event(event))) => {
                memory.learn(&event);
                match &event {
                    Event::Question { id, .. } => asked = Some(id.clone()),
                    Event::QuestionClosed { id } if asked.as_ref() == Some(id) => asked = None,
                    // Ending takes as long as it takes.
                    Event::Closing {} => pulse.forget(),
                    _ => {}
                }
                let first = matches!(event, Event::Snapshot { .. });
                let _ = updates.send_blocking(Update::Event(event));
                if first && std::mem::take(&mut memory.frozen) {
                    let _ = updates.send_blocking(Update::StartedAgain);
                }
            }
            Some(Input::Received(Received::Done(id))) => {
                sent.remove(&id);
            }
            Some(Input::Received(Received::Failed(id, problem))) => {
                let Some(command) = sent.remove(&id) else {
                    continue;
                };
                if problem.code == ErrorCode::NotReady {
                    let again = sender.clone();
                    thread::spawn(move || {
                        thread::sleep(RETRY_AFTER);
                        let _ = again.send(Input::Command(command));
                    });
                } else {
                    let _ = updates.send_blocking(Update::Refused(command, problem));
                }
            }
            // From a newer core, or a mistake; it must be possible to find out.
            Some(Input::Received(Received::Unknown(name))) => eprintln!("not understood: {name}"),
            Some(Input::Lost) => break,
            Some(Input::Quit) => {
                end = End::Quit;
                break;
            }
        }
        let health = pulse.check(Instant::now(), asked.is_some(), times);
        if health == Health::Dead {
            frozen = true;
            break;
        }
        if quiet != (health == Health::Quiet) {
            quiet = !quiet;
            let _ = updates.send_blocking(Update::Quiet(quiet));
        }
    }
    let known = if frozen {
        None
    } else {
        why_ended(&end, &mut core)
    };
    core.stop(if frozen { times.grace } else { STOP_PATIENCE });
    let _ = reader.join();
    // The connection ends a moment before the program: only now is it known.
    if core.ended() == Some(LEFT) {
        return End::Left;
    }
    if !matches!(end, End::Quit) {
        for command in unanswered(sent) {
            let _ = updates.send_blocking(Update::Unsent(command));
        }
    }
    // The reader's last word belongs to this connection, not to the next one.
    let kept: Vec<_> = inputs.try_iter().collect();
    for input in kept {
        match input {
            Input::Command(command) => {
                let _ = sender.send(Input::Command(command));
            }
            Input::Quit => return End::Quit,
            Input::Received(_) | Input::Lost => {}
        }
    }
    if frozen {
        memory.frozen = true;
        return End::Stopped(Reason::Failed, Some(answered.unwrap_or_default()));
    }
    known.map_or(end, |reason| End::Stopped(reason, None))
}

fn why_ended(end: &End, core: &mut CoreProcess) -> Option<Reason> {
    match end {
        End::Quit | End::Left => None,
        End::Stopped(..) => Some(why(core)),
    }
}

/// The exit codes are those of jarvis_core/__main__.py.
const LEFT: i32 = 4;

fn why(core: &mut CoreProcess) -> Reason {
    match core.ended() {
        Some(2) => Reason::NotSetUp,
        Some(3) => Reason::AlreadyRunning,
        _ => Reason::Failed,
    }
}

fn forward(mut events: Events, sender: Sender<Input>) -> JoinHandle<()> {
    thread::spawn(move || {
        while let Ok(received) = events.next() {
            if sender.send(Input::Received(received)).is_err() {
                return;
            }
        }
        let _ = sender.send(Input::Lost);
    })
}

/// Whether the core of this copy starts and answers, for tools/build_release.py.
pub fn try_core() -> Result<(), String> {
    let launch = find_core().ok_or("there is no core")?;
    let mut core = CoreProcess::start(launch).map_err(|error| error.to_string())?;
    let (endpoint, secret) = (core.endpoint.clone(), core.secret.clone());
    // A computer that has just unpacked it may still be reading all of it.
    let patience = START_PATIENCE * 3;
    let connected = Client::connect(&endpoint, &secret, patience, || core.ended().is_none());
    let answer = match connected {
        Ok((_client, mut events)) => events.next().map_err(|error| format!("{error:?}")),
        Err(error) => Err(format!("{error:?}, ended: {:?}", core.ended())),
    };
    core.stop(STOP_PATIENCE);
    match answer? {
        Received::Event(Event::Snapshot { .. }) => Ok(()),
        other => Err(format!("unexpected: {other:?}")),
    }
}

/// The core of a release, beside this program.
pub fn packaged_core() -> Option<PathBuf> {
    let name = if cfg!(windows) {
        "jarvis-core.exe"
    } else {
        "jarvis-core"
    };
    let core = std::env::current_exe().ok()?.with_file_name(name);
    core.is_file().then_some(core)
}

/// Otherwise the project folder: around this program, or around the current folder.
fn find_core() -> Option<Launch> {
    let log = || std::env::var_os("JARVIS_CORE_LOG").and_then(|path| File::create(path).ok());
    if let Some(program) = packaged_core() {
        return Some(Launch {
            folder: program.parent()?.to_path_buf(),
            program,
            arguments: vec!["--connect".into()],
            log: log(),
        });
    }
    let program = std::env::current_exe().ok();
    let here = std::env::current_dir().ok();
    let folder = [program, here].into_iter().flatten().find_map(|start| {
        start
            .ancestors()
            .find(|folder| folder.join("jarvis_core/__main__.py").is_file())
            .map(Path::to_path_buf)
    })?;
    let python = std::env::var_os("JARVIS_PYTHON").map_or_else(
        || {
            folder.join(if cfg!(windows) {
                ".venv/Scripts/python.exe"
            } else {
                ".venv/bin/python"
            })
        },
        PathBuf::from,
    );
    Some(Launch {
        program: python,
        arguments: ["-m", "jarvis_core", "--connect"].map(str::to_owned).into(),
        folder,
        log: log(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    const SECOND: Duration = Duration::from_secs(1);

    /// Seconds of the window's clock, looked at once a second.
    fn watched(pulse: &mut Pulse, start: Instant, from: u32, to: u32, waiting: bool) -> Health {
        let times = Times::default();
        let mut health = Health::Fine;
        for second in from..=to {
            health = pulse.check(start + SECOND * second, waiting, &times);
        }
        health
    }

    #[test]
    fn a_silent_core_is_told_and_then_dead() {
        let start = Instant::now();
        let mut pulse = Pulse::new(start);
        pulse.beat(start);
        assert_eq!(watched(&mut pulse, start, 1, 19, false), Health::Fine);
        assert_eq!(watched(&mut pulse, start, 20, 39, false), Health::Quiet);
        assert_eq!(watched(&mut pulse, start, 40, 40, false), Health::Dead);
    }

    #[test]
    fn a_slow_start_is_not_judged() {
        let start = Instant::now();
        let mut pulse = Pulse::new(start);
        assert_eq!(watched(&mut pulse, start, 1, 600, false), Health::Fine);
    }

    #[test]
    fn after_sleep_the_count_starts_anew() {
        let start = Instant::now();
        let mut pulse = Pulse::new(start);
        pulse.beat(start);
        watched(&mut pulse, start, 1, 30, false);
        // An hour passes without a look.
        assert_eq!(watched(&mut pulse, start, 3600, 3600, false), Health::Fine);
        assert_eq!(watched(&mut pulse, start, 3601, 3639, false), Health::Quiet);
        assert_eq!(watched(&mut pulse, start, 3640, 3640, false), Health::Dead);
    }

    #[test]
    fn a_core_that_waits_for_an_answer_is_not_frozen() {
        let start = Instant::now();
        let mut pulse = Pulse::new(start);
        pulse.beat(start);
        assert_eq!(watched(&mut pulse, start, 1, 300, true), Health::Fine);
        assert_eq!(watched(&mut pulse, start, 301, 319, false), Health::Fine);
    }

    fn said(text: &str) -> Command {
        Command::Send {
            text: text.into(),
            chat_id: Some("a".into()),
        }
    }

    #[test]
    fn words_typed_while_there_is_no_core_go_back_to_the_person() {
        let (tell, updates) = async_channel::unbounded();
        let (sender, inputs) = channel();
        let link = Link(sender);
        // It used to be taken for a press of "Try again" and was gone.
        link.send(said("hello"));
        assert!(matches!(
            wait_for_restart(&tell, &inputs, None),
            Wait::Asked
        ));
        assert_eq!(updates.try_recv(), Ok(Update::Unsent(said("hello"))));
        link.send(Command::Wake {});
        assert!(matches!(
            wait_for_restart(&tell, &inputs, None),
            Wait::Asked
        ));
        assert!(updates.try_recv().is_err());
    }

    #[test]
    fn what_a_core_did_not_answer_is_known_in_its_order() {
        let sent = HashMap::from([
            (9, said("second")),
            (7, Command::Interrupt {}),
            (4, said("first")),
        ]);
        assert_eq!(unanswered(sent), [said("first"), said("second")]);
    }

    /// A core made of a few lines, see fake_core.py.
    #[cfg(unix)]
    fn fake(mode: &'static str, notes: &Path) -> impl Fn() -> Option<Launch> + Send + 'static {
        let source = Path::new(env!("CARGO_MANIFEST_DIR"));
        let (folder, notes) = (source.to_path_buf(), notes.to_path_buf());
        move || {
            Some(Launch {
                program: "python3".into(),
                arguments: vec![
                    folder.join("tests/fake_core.py").display().to_string(),
                    mode.into(),
                    notes.display().to_string(),
                ],
                folder: folder.clone(),
                log: None,
            })
        }
    }

    #[cfg(unix)]
    fn short() -> Times {
        let millis = Duration::from_millis;
        Times {
            quiet: millis(400),
            dead: millis(900),
            jump: SECOND * 10,
            tick: millis(20),
            steady: Duration::ZERO,
            retry: millis(1500),
            grace: millis(50),
        }
    }

    #[cfg(unix)]
    fn next(updates: &async_channel::Receiver<Update>) -> Update {
        let until = Instant::now() + SECOND * 20;
        loop {
            if let Ok(update) = updates.try_recv() {
                return update;
            }
            assert!(Instant::now() < until, "nothing came");
            thread::sleep(Duration::from_millis(5));
        }
    }

    #[cfg(unix)]
    #[test]
    fn a_frozen_core_is_ended_and_the_chat_reopened_ten_times() {
        let notes = std::env::temp_dir().join(format!("jarvis-frozen-{}", std::process::id()));
        let _ = std::fs::remove_file(&notes);
        let (tell, updates) = async_channel::unbounded();
        let (link, worker) = start_with(tell, fake("freeze", &notes), short());
        let (mut again, mut told) = (0, 0);
        let began = Instant::now();
        while again < 10 {
            match next(&updates) {
                Update::Quiet(true) => told += 1,
                Update::StartedAgain => again += 1,
                Update::Stopped(reason) => panic!("{reason:?}"),
                _ => {}
            }
        }
        assert_eq!(told, 10);
        assert!(began.elapsed() < SECOND * 60);
        link.quit();
        worker.join().unwrap();
        // What each start was told about the one before.
        let starts = std::fs::read_to_string(&notes).unwrap();
        let starts: Vec<_> = starts.lines().collect();
        assert_eq!(starts.len(), 11);
        assert_eq!(starts[0], "-");
        assert!(starts[1..].iter().all(|line| *line == "chat-1 True False"));
        let _ = std::fs::remove_file(&notes);
    }

    #[cfg(unix)]
    #[test]
    fn after_three_failures_it_tries_again_by_itself() {
        let notes = std::env::temp_dir().join(format!("jarvis-failing-{}", std::process::id()));
        let (tell, updates) = async_channel::unbounded();
        let times = Times {
            steady: SECOND * 60,
            ..short()
        };
        let (link, worker) = start_with(tell, fake("fail", &notes), times);
        for _ in 0..3 {
            assert_eq!(next(&updates), Update::Starting);
        }
        assert_eq!(next(&updates), Update::Stopped(Reason::Failed));
        let waited = Instant::now();
        assert_eq!(next(&updates), Update::Starting);
        assert!(waited.elapsed() >= Duration::from_millis(1400));
        // One try, and it waits again.
        assert_eq!(next(&updates), Update::Stopped(Reason::Failed));
        // A press does not wait.
        link.send(Command::Wake {});
        let pressed = Instant::now();
        assert_eq!(next(&updates), Update::Starting);
        assert!(pressed.elapsed() < Duration::from_millis(1000));
        link.quit();
        worker.join().unwrap();
        let _ = std::fs::remove_file(&notes);
    }
}
