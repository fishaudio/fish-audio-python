# Realtime TTS: text buffering and flush

The server holds the last sentence it received until more text, a `flush` event or `stop` arrives. When an LLM says "One moment." and then runs a tool, that sentence is not spoken until the pause ends, unless a `flush` is sent. A `flush` after a complete sentence is safe. Inside a sentence it adds pauses and can change the words: "3." then "5" is read "three, five".

## Rule

**Explicit flush.** The text stream accepts a flush. It is sent as the `flush` event at its place among the text chunks, never as text.

**Automatic flush**, on by default:

- When the text sent since the last flush ends a sentence and the text stream then gives nothing for **300 ms**, the SDK sends one `flush`. At most one per pause.
- A sentence ends with `! ? … 。 ！ ？`, or with a `.` or `．` that does not directly follow a digit (`\p{Nd}`, as the language's own Unicode tables know it). Closing quotes or brackets may follow: `" ' ” ’ ) ] } 」 』 》`.
- Trailing spaces, tabs and line breaks are left out of the check; no other whitespace is. They are remembered as one space, so the result does not depend on how the source splits its text: `"Ready? "` then `"\""` is treated like `"Ready? \""`.
- Only the last 32 characters before that trailing whitespace are looked at.
- A new item cancels a pending flush; if the text still ends a sentence, for example after a chunk of only whitespace, the 300 ms start again. The end of the text stream and the end of the session cancel it too. A flush never goes after text that arrived later.
- The caller can turn it off, and nothing else. A caller who wants another policy turns it off and sends explicit flushes.

**Known limits.** "Dr." before a pause counts as the end of a sentence. A sentence that ends in a number ("Your gate is 2.") gets no automatic flush.

## Language differences

| | Python | TypeScript | Go |
| --- | --- | --- | --- |
| Explicit flush | `FlushEvent()` | `new FlushEvent()` | `fishaudio.Flush` |
| Turn automatic flush off | `auto_flush=False` | `autoFlush: false` | `WebSocketOptions.AutoFlush`, a pointer to `false` |
| The 32 characters are | code points | UTF-16 units | bytes, cut at the start of a character |

After a long run of closing quotes or brackets (about 30; in Go about 10 CJK ones), a digit before the period falls out of the 32 characters and is not seen.

## Verification

| | Python: `tests/unit/test_tts_flush.py`, `test_sync` and `test_async` | TypeScript: `tests/tts-realtime-flush.test.ts` | Go: `tts_flush_test.go` |
| --- | --- | --- | --- |
| Explicit flush in its place | not covered; `test_realtime.py`: `test_events_pass_through` covers only the encoding | "sends a FlushEvent from the text stream at its place between the texts" | `TestStreamWebSocket_FlushIsSentInOrderAndNeverAsText` |
| Once after a sentence | case "after a sentence" | "flushes once when the text stream pauses after the end of a sentence" | `TestStreamWebSocket_AutoFlushAfterSentenceAndPause` |
| Not mid-sentence or after a number | cases "not mid-sentence, not after a number", "not after a fullwidth number" | "does not flush when the text stream pauses mid-sentence or after a number" | `TestStreamWebSocket_NoAutoFlushMidSentenceOrAfterNumber` |
| A split before a quote changes nothing | case "same text, split before a quote" | the same test | `TestStreamWebSocket_SameTextSameFlushHoweverSplit` |
| Turned off | case "turned off" | "does not flush on its own with autoFlush: false" | `TestStreamWebSocket_AutoFlushOff` |

The tests pause for longer than 300 ms. None of them checks the exact delay.

The split tests send only the split text. Go's `TestAppendTail` also checks the same text unsplit, and that no more than the 32 characters (in Go, bytes) are kept. No Python or TypeScript test checks that limit.
