---
name: rebuild-verify-voice
description: Rebuild and reinstall the local macOS OpenMausBot app from this checkout, open it (stopping pnpm dev:server and clearing a stale data-folder lease when needed), then prove a bot message is read aloud in full through the local VieNeu/Chatterbox voice server. Use after changing TTS or voice code, or when asked to "rebuild the app and test the speaker button".
---

# Rebuild, open, and verify a spoken message

Builds on `mac-local-app` (`.claude/skills/mac-local-app/omb-mac.sh`), which owns
packaging, install, launch and the lease. This skill adds the order of steps and
the voice check. It touches the user's real app and `~/.openmausbot`. Run the
code tests and the isolated fixture (`docs/verification/README.md`) before this.
This skill is the last-mile check in the real app.

`M=.claude/skills/mac-local-app/omb-mac.sh`, run from the repository root.

## 1. Rebuild and install

1. `$M status`. Note the build, installed copy, `dev server` PID, lease and ports.
2. `$M package` **in the background** (several minutes). Wait for `built …/OpenMausBot.app`.
3. `$M install`. It replaces `/Applications/OpenMausBot.app` only when that is a
   local ad-hoc build. On a Developer ID release it refuses: stop and ask.
   Never pass `--replace-release` unasked.

## 2. Open the app

1. If `status` shows a `dev server` PID, it shares `~/.openmausbot` with the
   packaged app. **Ask the user** before stopping it, then `kill -TERM <pid>` and
   wait for it to exit.
2. Lease: `$M clear-lease`. It removes the lease only when its holder is dead.
   If it reports a live holder that is not the app you are replacing, ask. Never
   delete a live lease.
3. `$M launch`. Expect `server ready … port=8799`. "computer control:
   unavailable … Accessibility and Screen Recording required" is normal after a
   new signature. Tell the user to re-grant both permissions for
   `/Applications/OpenMausBot.app` in System Settings if they need computer use.
   It does not affect voice.

## 3. Verify a message is spoken in full

The packaged server answers `/api/tts/*` only to the desktop app or a paired
device (403 "must come from the desktop app"). So the real proof is the
speaker button in the app, with VieNeu's own log as evidence.

1. **Pick a message.** Only bots with a voice show a working speaker button.
   - `curl -s http://127.0.0.1:8799/api/bots` lists each bot's `voice`. It is a
     read and is allowed. The global `tts.voice` may be empty.
   - `pnpm -s control:omb messages "<bot>" --port 8799 --limit 30` gives the
     bot's latest messages. Take the longest `role: bot`, `kind: text` reply
     (several sentences, ideally with markdown).
2. **Find VieNeu's log.** `lsof -nP -iTCP:18765 -sTCP:LISTEN -t` gives the
   PID, and `lsof -p <pid>` shows where fd 1/2 write. That is usually
   `/private/tmp/vieneu.log`. Record its current line count.
3. **Expected blocks.** Write the message text to a scratchpad file, then:
   `npx tsx -e 'import {toUtterances,VOICE_FIRST_BLOCK_MAX_CHARS} from "./server/tts/speech-text.ts"; import {readFileSync} from "node:fs"; console.log(JSON.stringify(toUtterances(readFileSync(process.argv[1],"utf8"),{firstBlockMaxChars:VOICE_FIRST_BLOCK_MAX_CHARS})))' <file>`
4. **Ask the user** to click the speaker on that message, to keep OpenMausBot in
   front until it finishes, and to say what they heard. Answering a question
   card moves focus to Claude, so ask for the result only after playback.
   Speech errors are not shown in a chat, only in call views. "Went silent"
   can mean an error. Ask them to open View → Toggle Developer Tools → Console
   when it stops early.
5. **Compare.** In the log lines added since step 2:
   - every expected block has an `input='…'` line followed by `200 OK`;
   - none gives up for good. A `429 Too Many Requests` followed by a later `200`
     for the same input is the adapter waiting its turn, which is fine;
   - the last expected block is there.
   Report the counts and the user's listening result. If a block is missing or
   only ever 429, the reply was cut off. If the log stops at block k+3 without
   errors, the server is fine: the renderer never got past block k. The queue
   asks for block k+3 only after block k's `ended` fires. Go to step 4.

## 4. Reproduce a renderer stall in Chromium

1. `node --experimental-strip-types scripts/control-omb.ts launch` in the
   background. Read the printed port, then `PATCH /api/config` with
   `{"tts":{"provider":"chatterbox","baseUrl":"http://127.0.0.1:18765","model":"vieneu-v3-turbo","voice":"<voice>"}}`.
2. Add a temporary `.claude/launch.json` entry:
   `env OMB_PORT=<fixture port> OMB_UI_PORT=5208 pnpm exec vite --host 127.0.0.1`
   (port 5208). Open it with `preview_start`. Never point it at 8799, the live app.
3. In the page, via `javascript_tool`:
   - wrap `window.Audio` to log `playing` / `ended` / `error` / `pause` with
     `performance.now()`;
   - `const { speaker } = await import("/src/lib/tts/index.ts")`;
   - `speaker.subscribe(...)`;
   - `speaker.speak(text, { voiceId })`.
4. Read the log afterwards. Calls take seconds, so trust the timestamps, not
   when you read. Each clip should start and end in order, followed by
   `speak resolved`. Compare against the Electron app's behaviour.
5. Stop the preview and the fixture, and remove the launch entry.

## 5. Clipped sentence starts: a listening A/B

The user's ears are the only measuring tool here, so test one variable at a time
and ask after each run.

1. **Device:** run `system_profiler SPAudioDataType` and note the default output
   (Bluetooth or wired).
2. **Device vs app:** `afplay` the same VieNeu clip with 0, 400 and 1000 ms of
   silence in front, about 4 s apart. If all three are complete, the device is
   fine and the loss is in the app's playback path.
3. **Element vs stream:** serve a scratchpad page (`python3 -m http.server`) and
   open it in the browser pane. Play 4 clips there in two ways:
   - **A:** a new `<audio>` per clip, torn down on `ended`, which is what
     `Speaker` does;
   - **B:** one `AudioContext` with the buffers scheduled back to back.
   Ask which one clipped.

Result on 2026-11-26 with Bluetooth headphones: `afplay` was complete
at every lead-in, A clipped every sentence start, and B was complete. `Speaker`
now plays through one `AudioContext`. If starts clip again, check first whether
something reintroduced a media element per block.

## Startup notes

After a re-sign, the app can sit without a server until the user answers a
macOS Keychain or permission dialog. If `server ready` with a new pid does not
appear within a minute, ask the user to check the screen before debugging.
Mark the VieNeu log line count right before each play you want to count.

## Repeatable check without the app

`speak-check.py PORT VOICE` (stdin: the text) does the same prepare +
3-in-flight render the speaker button does. It exits non-zero unless every
block returns audio. Use it against a server that accepts loopback calls: the
isolated fixture from `scripts/control-omb.ts launch`, or `pnpm dev:server`.
Point that server's `tts` config at VieNeu first. Never use it against the
packaged app, which refuses it.
