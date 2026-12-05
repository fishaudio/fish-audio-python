# Realtime TTS: text buffering and flush

The rule every Fish Audio SDK (Python, TypeScript, Go) follows for realtime text to speech (`/v1/tts/live`). Kept in step by hand across the three repositories (see `../README.md`).

## What the server does

The client sends `start`, then `text` events, then `stop`. The server starts synthesizing once it has about 50 characters, and it holds the last sentence it received until more text, a `flush` event or `stop` arrives. So text that stops arriving while the stream stays open (an LLM says "One moment." and then runs a tool; the next turn on the same connection) is not spoken until the pause ends.

A `flush` with nothing buffered does nothing. A `flush` after a complete sentence keeps the words (at most the break after that sentence gets a little longer); a `flush` inside a sentence adds pauses and can change the words ("3." then "5" is read "three, five").

## Explicit flush

The text stream accepts an explicit flush. It is sent as the `flush` event at its place among the text chunks, never as text.

| SDK | Explicit flush |
| --- | --- |
| Python | `FlushEvent()` |
| TypeScript | `new FlushEvent()` |
| Go | `fishaudio.Flush` |

## Automatic flush

- When the text sent since the last flush ends a sentence and the text stream then gives nothing new for **300 ms**, the SDK sends one `flush`. At most one per pause.
- A sentence ends with `! ? … 。 ！ ？`, or with a `.` or `．` that does not directly follow a digit (`\p{Nd}`, as the language's own Unicode tables know it), optionally followed by closing quotes or brackets (`" ' ” ’ ) ] } 」 』 》`). Trailing spaces, tabs and line breaks are left out of the check; no other whitespace is. Only the last 32 characters (Python: code points, TypeScript: UTF-16 units, Go: bytes cut at a rune start) before them are looked at.
- The result does not depend on how the source splits its text: trailing whitespace left out of the check is remembered as one space, so `"Ready? "` then `"\""` is treated like `"Ready? \""`.
- Any new item cancels a pending automatic flush; an explicit flush also resets what is looked at. Whitespace-only chunks count as text. The end of the text stream (`stop` follows) and the end of the session cancel it.
- The flush keeps its place in the order of events: it never goes after text that arrived later.
- Not configurable beyond on and off: the 300 ms, the sentence ends and the 32 characters are fixed. A caller who wants another policy turns it off and sends explicit flushes.
- On by default. The default is one constant in each SDK, so changing it is a one-line change.

| SDK | Switch | Default constant |
| --- | --- | --- |
| Python | `auto_flush=` on `tts.stream_websocket` (sync and async) | `AUTO_FLUSH_DEFAULT` in `fishaudio/resources/realtime.py` |
| TypeScript | `autoFlush` in the fourth argument of `textToSpeech.convertRealtime` | `AUTO_FLUSH_DEFAULT` in `src/client/websocket/TextToSpeechWebSocketClient.ts` |
| Go | `WebSocketOptions.AutoFlush` (`*bool`, nil = default) | `autoFlushDefault` in `tts.go` |

Known limits: an abbreviation such as "Dr." followed by a pause of 300 ms or more is flushed, which leaves a short break before the next word (the words stay right). A sentence that ends in a number ("Your gate is 2.") gets no automatic flush; send an explicit one. When about 30 or more closing quotes or brackets follow the period (in Go, about 10 CJK ones: the window counts bytes), the digit before it falls out of the 32-character window and is not seen.
