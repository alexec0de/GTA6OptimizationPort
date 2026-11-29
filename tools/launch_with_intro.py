"""Play the package intro alongside the runtime and hand the window back at the menu."""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / ".build" / "runtime"
sys.path.insert(0, str(ROOT / "vendor" / "leonida" / "tools"))

# These are the game and session states of the local 1.0.2.1 build.
GAME = "0x7446510"
SESSION = "0x98f828c"


def peek_states(line):
    if b"[rt] peek t=" not in line:
        return None
    values = dict(re.findall(rb"(0x[0-9a-f]+)=([0-9a-f]+)", line))
    return tuple(int(values.get(key.encode(), b"0"), 16) & 0xffffffff for key in (GAME, SESSION))


def main():
    game_dir, run = map(Path, sys.argv[1:])
    fields = [v for v in os.environ.get("LEONIDA_PEEK", "").split(",") if v]
    for rva in (GAME, SESSION):
        if rva not in fields:
            fields.append(rva)
    env = dict(os.environ, GTA6_EMBEDDED_INTRO="1", LEONIDA_PEEK=",".join(fields))
    marker = run / "after-player.ready"
    capture_menu = env.get("GTA6_CAPTURE_AFTER_PLAYER") == "1" and "LEONIDA_PRESENT_DUMP" not in env
    capture_story = (env.get("GTA6_CAPTURE_STORY_LOAD") == "1" and not capture_menu
                     and "LEONIDA_PRESENT_DUMP" not in env)
    if capture_story:
        env.setdefault("LEONIDA_TRACE_UI_TABLE", "1")
        marker = run / "story-load.ready"
        env.update(LEONIDA_PRESENT_DUMP=f"{run / 'story-load-frame'},30", GTA6_MENU_FRAME_MARKER=str(marker))
    if capture_menu:
        env.setdefault("LEONIDA_TRACE_UI_TABLE", "1")
        env.update(LEONIDA_PRESENT_DUMP=f"{run / 'after-player-frame'},60", GTA6_MENU_FRAME_MARKER=str(marker))
    if env.get("GTA6_USE_FAST_XMEM") == "1":
        # The launcher has already set a working fallback on the project drive.
        try:
            scratch = Path((ROOT / "local" / "fast-xmem-dir.txt").read_text(encoding="utf-8-sig").strip())
            if scratch.is_absolute() and shutil.disk_usage(scratch).free >= 8 * 1024**3:
                env["LEONIDA_XMEM_BACKING_DIR"] = str(scratch)
        except OSError:
            pass
    env.setdefault("LEONIDA_PEEK_SECONDS", "2")
    if env.get("GTA6_USE_FAST_XMEM") == "1":
        try:
            configured = (ROOT / "local" / "fast-xmem-dir.txt").read_text(encoding="utf-8-sig").strip()
            scratch = Path(configured)
            if scratch.is_absolute() and scratch.is_dir() and shutil.disk_usage(scratch).free >= 8 * 1024**3:
                env["LEONIDA_XMEM_BACKING_DIR"] = str(scratch)
        except OSError:
            pass  # The launcher's workspace scratch directory remains available.
    log = run / "runtime.log"
    started = time.monotonic()
    with (run / "modules.log").open("wb") as out, log.open("wb") as err:
        game = subprocess.Popen([BIN / "gta6rt.exe", "--first-run-ui",
                                 game_dir / "game_scarlett_master.exe", "--overlay",
                                 ROOT / "local" / "overlay", "--trace", run / "boot.jsonl"],
                                env=env, stdout=out, stderr=err)
    movie = None
    done = run / "intro.done"
    with (run / "intro.log").open("w", encoding="utf-8") as report:
        print(f"Temporary memory directory: {env.get('LEONIDA_XMEM_BACKING_DIR', '')}", file=report, flush=True)
        try:
            import bink_play

            archive = game_dir / "movies.rpf"
            rows = bink_play.load_names(archive, game_dir / "common.rpf")
            hit, _ = bink_play.pick(rows, "Stinger/RSG_STINGER.bk2")
            if hit is None:
                raise ValueError("RSG_STINGER.bk2 was not found")
            with log.open("rb") as reader:
                # Keep partial log lines until the next read.
                pending = b""
                while game.poll() is None:
                    lines = (pending + reader.read()).split(b"\n")
                    pending = lines.pop()
                    if any(peek_states(line) == (3, 3) for line in lines):
                        (run / "menu.ready").touch()
                        print(f"First-run menu ready after {time.monotonic() - started:.1f} s.", file=report, flush=True)
                        break
                    if movie is None:
                        movie = subprocess.Popen([BIN / "bink_play.exe", f"{archive}@{hit[1]}",
                                                  "--game-dir", game_dir], stdout=report, stderr=report,
                                                 env=dict(os.environ, GTA6_INTRO_DONE=str(done),
                                                          GTA6_INTRO_GAME_PID=str(game.pid)))
                    if movie.poll() is not None:
                        break
                    time.sleep(0.25)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"Intro unavailable: {exc}", file=report)
        finally:
            if movie is not None and movie.poll() is None:
                done.touch()
                try:
                    movie.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    movie.terminate()
                    movie.wait()
    if (capture_menu or capture_story) and game.poll() is None:
        # Replay the shared runtime log from startup. In the 1.0.2.1 trace,
        # PLAYER changes the session to 13, then story loading changes it to 0.
        try:
            with log.open("rb") as reader:
                seen_menu = seen_player = False
                story_samples = 0
                pending = b""
                while game.poll() is None:
                    lines = (pending + reader.read()).split(b"\n")
                    pending = lines.pop()
                    for line in lines:
                        states = peek_states(line)
                        if states is None:
                            continue
                        if states != (3, 0):
                            story_samples = 0
                        if states == (3, 3):
                            seen_menu, seen_player = True, False
                        elif seen_menu and states == (3, 13):
                            seen_player = True
                            if capture_menu:
                                break
                        elif capture_story and seen_player and states == (3, 0):
                            # The first sample precedes the story archive opens.
                            # Take the frame four seconds into this state (two more peeks).
                            story_samples += 1
                            if story_samples >= 3:
                                break
                    else:
                        time.sleep(0.25)
                        continue
                    marker.touch()
                    break
        except OSError as exc:
            print(f"Frame capture unavailable: {exc}", file=sys.stderr, flush=True)
    status = game.wait()
    with (run / "intro.log").open("a", encoding="utf-8") as report:
        print(f"Game process exited after {time.monotonic() - started:.1f} s, status 0x{status & 0xffffffff:08X}.", file=report)
    return status


if __name__ == "__main__":
    sys.exit(main())
