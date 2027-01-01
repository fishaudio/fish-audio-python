# Changelog

## [1.24.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.23.3...fish-audio-sdk-v1.24.0) (2027-01-01)


### Features

* PermissionDeniedError for 403; PermissionError stays as an alias ([#345](https://github.com/fishaudio/fish-audio-python/issues/345)) ([4dcd166](https://github.com/fishaudio/fish-audio-python/commit/4dcd1660cd6ea1bbf4856c51788cd531a97c6ace))


### Bug Fixes

* **agents:** reject a NaN timeout or poll_interval in tests.batches.wait() ([#343](https://github.com/fishaudio/fish-audio-python/issues/343)) ([507c563](https://github.com/fishaudio/fish-audio-python/commit/507c56338b9d6b66a921b87ea67e565d688cfaa5))
* **realtime:** end calls that waited forever in the older package, and refuse a used text generator ([#340](https://github.com/fishaudio/fish-audio-python/issues/340)) ([dc2ddf7](https://github.com/fishaudio/fish-audio-python/commit/dc2ddf74224e49563df1b658c5394765f9ea01fa))
* **realtime:** let a caller's own TimeoutError end a sync session ([#337](https://github.com/fishaudio/fish-audio-python/issues/337)) ([07d6b8f](https://github.com/fishaudio/fish-audio-python/commit/07d6b8f0ccc2b639e38fb02baa3a38caabb3f27d))
* **realtime:** let what a signal handler raises end a sync session ([#339](https://github.com/fishaudio/fish-audio-python/issues/339)) ([e5965c7](https://github.com/fishaudio/fish-audio-python/commit/e5965c78c08b25e02525dee79e392e77c8dfcbb9))
* say that s1 and transcribe-1 have been retired ([#347](https://github.com/fishaudio/fish-audio-python/issues/347)) ([5146fa7](https://github.com/fishaudio/fish-audio-python/commit/5146fa7b3f98f401fd4a95c9f8f190d55464789d))
* stop a very long run of retries from raising OverflowError ([#341](https://github.com/fishaudio/fish-audio-python/issues/341)) ([e27e0af](https://github.com/fishaudio/fish-audio-python/commit/e27e0af789a8d8e2a29955f79ad96945fd8cefdd))
* **tts:** keep the async stream alive for a slow caller, and warn that queue_size has no effect there ([#344](https://github.com/fishaudio/fish-audio-python/issues/344)) ([1c71b74](https://github.com/fishaudio/fish-audio-python/commit/1c71b74261bffedabd461226ba2564dae073bdca))
* **utils:** raise PlaybackError with the complete audio when mpv fails ([#342](https://github.com/fishaudio/fish-audio-python/issues/342)) ([72f0cbd](https://github.com/fishaudio/fish-audio-python/commit/72f0cbd5bb605d5fccb79187a2cfe31fe8cef5ea))

## [1.23.3](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.23.2...fish-audio-sdk-v1.23.3) (2026-12-28)


### Bug Fixes

* **legacy:** raise the text stream's error from WebSocketSession.tts ([#333](https://github.com/fishaudio/fish-audio-python/issues/333)) ([e4794fe](https://github.com/fishaudio/fish-audio-python/commit/e4794fe1ed648cb73ebe0cd80051c875f2e0b033))
* say what to do when a key, a scope or credit is refused ([#331](https://github.com/fishaudio/fish-audio-python/issues/331)) ([f24eac6](https://github.com/fishaudio/fish-audio-python/commit/f24eac61550bb620a2957e24dc24b0a4826bdabb))


### Documentation

* make the docstring examples run as printed ([#332](https://github.com/fishaudio/fish-audio-python/issues/332)) ([f949fa8](https://github.com/fishaudio/fish-audio-python/commit/f949fa85617bdfa4c2c9be3b391bea8caf87fc14))
* say how to set a proxy and the WebSocket keepalive timeout ([#335](https://github.com/fishaudio/fish-audio-python/issues/335)) ([27cc0c2](https://github.com/fishaudio/fish-audio-python/commit/27cc0c2fe53a712f38f8796c9790b367a4465362))
* say which clients use WebSocketOptions.queue_size, and the real defaults ([#336](https://github.com/fishaudio/fish-audio-python/issues/336)) ([ea9afc2](https://github.com/fishaudio/fish-audio-python/commit/ea9afc2fe20669bc5344924cfced439d541f7fa1))

## [1.23.2](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.23.1...fish-audio-sdk-v1.23.2) (2026-12-27)


### Bug Fixes

* **realtime:** end a session that is closed while it connects ([#327](https://github.com/fishaudio/fish-audio-python/issues/327)) ([869927b](https://github.com/fishaudio/fish-audio-python/commit/869927b8af50c049a6425febdaaf0d6bb7d4e268))


### Documentation

* install the coding-agent skills with their reference pages ([#329](https://github.com/fishaudio/fish-audio-python/issues/329)) ([d3d5156](https://github.com/fishaudio/fish-audio-python/commit/d3d51565653383c2ba057f7f11483e0aef9327da))

## [1.23.1](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.23.0...fish-audio-sdk-v1.23.1) (2026-12-25)


### Bug Fixes

* leave None in a list out of the query ([#325](https://github.com/fishaudio/fish-audio-python/issues/325)) ([6646b7b](https://github.com/fishaudio/fish-audio-python/commit/6646b7ba277ea89381f391cde1a555277cb59ae4))
* **realtime:** keep the session when an async call is cancelled while it sends ([#326](https://github.com/fishaudio/fish-audio-python/issues/326)) ([f224f4a](https://github.com/fishaudio/fish-audio-python/commit/f224f4ab623aa38949fdcae07bbdef85468a7835))

## [1.23.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.22.1...fish-audio-sdk-v1.23.0) (2026-12-24)


### Features

* **agents:** campaign report, rejudge and more fields in the inbound call answer ([#322](https://github.com/fishaudio/fish-audio-python/issues/322)) ([0ad66d0](https://github.com/fishaudio/fish-audio-python/commit/0ad66d08fc715aab735f1e4cd4d49be1d5e353a9))


### Bug Fixes

* leave None in a list out of a form that has a file ([#321](https://github.com/fishaudio/fish-audio-python/issues/321)) ([49cb3c0](https://github.com/fishaudio/fish-audio-python/commit/49cb3c0e5a84244aad6bf13d8f7892e4911c3ec7))


### Documentation

* make the campaign outcomes example safe to run again ([#324](https://github.com/fishaudio/fish-audio-python/issues/324)) ([21ea2f3](https://github.com/fishaudio/fish-audio-python/commit/21ea2f396331eb31d47b8665916bd2d67278b987))

## [1.22.1](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.22.0...fish-audio-sdk-v1.22.1) (2026-12-23)


### Bug Fixes

* older package says why a streamed call failed ([#319](https://github.com/fishaudio/fish-audio-python/issues/319)) ([59223f4](https://github.com/fishaudio/fish-audio-python/commit/59223f452a85fe58b082a174d156f6a887111d29))
* **request:** send a form without files as multipart, as TypeScript and Go do ([#317](https://github.com/fishaudio/fish-audio-python/issues/317)) ([e016d72](https://github.com/fishaudio/fish-audio-python/commit/e016d7232fdd9f597c697a2970cdf6817ecbb2ba))


### Documentation

* Go sends voice and account reads again, in the shared error table ([#318](https://github.com/fishaudio/fish-audio-python/issues/318)) ([67cde79](https://github.com/fishaudio/fish-audio-python/commit/67cde79d6c4b49c73c144cf793cad576b5317569))

## [1.22.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.21.0...fish-audio-sdk-v1.22.0) (2026-12-23)


### Features

* **errors:** read error_code from the response body when the header is missing ([#314](https://github.com/fishaudio/fish-audio-python/issues/314)) ([d980947](https://github.com/fishaudio/fish-audio-python/commit/d9809475ea9ec5d28b8151cd8020906768848c13))


### Bug Fixes

* clearer signals: legacy package warning, speed error, visibility docstring ([#316](https://github.com/fishaudio/fish-audio-python/issues/316)) ([ce91940](https://github.com/fishaudio/fish-audio-python/commit/ce919409eb25fc3373d2d7d8b6a4bd7ad00f1117))
* ignore non-finite Retry-After values in APIError ([#313](https://github.com/fishaudio/fish-audio-python/issues/313)) ([f7ee941](https://github.com/fishaudio/fish-audio-python/commit/f7ee941a62d964516c5fe3a4ccff6dda852fc721))

## [1.21.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.20.0...fish-audio-sdk-v1.21.0) (2026-12-22)


### Features

* **asr:** change language_hints mid-session with configure ([#310](https://github.com/fishaudio/fish-audio-python/issues/310)) ([9037d72](https://github.com/fishaudio/fish-audio-python/commit/9037d722fd26f2bb2a05d0a7a0264a16ff7eb807))


### Bug Fixes

* **tts:** raise when a timestamps stream ends in the middle of an event ([#312](https://github.com/fishaudio/fish-audio-python/issues/312)) ([2f79085](https://github.com/fishaudio/fish-audio-python/commit/2f790856185a47156827de9eff3c2e6416e81fe9))


### Documentation

* correct the note on a repeated knowledge source update ([#309](https://github.com/fishaudio/fish-audio-python/issues/309)) ([33a2bd3](https://github.com/fishaudio/fish-audio-python/commit/33a2bd32d942a69aee45f96755bd866a7bb4d337))

## [1.20.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.19.0...fish-audio-sdk-v1.20.0) (2026-12-21)


### Features

* **account:** add get_billing_usage() for GET /v1/billing/usage ([#303](https://github.com/fishaudio/fish-audio-python/issues/303)) ([1cd27fa](https://github.com/fishaudio/fish-audio-python/commit/1cd27fa3cc66b90cfc12ec2747c91ac0912693c8))
* **agents:** data retention, knowledge sources from a web page, campaign time zones ([#304](https://github.com/fishaudio/fish-audio-python/issues/304)) ([14e521f](https://github.com/fishaudio/fish-audio-python/commit/14e521f614e41b5925e4cef3f9fe3534e459b8c4))
* **asr:** realtime speaker_turns ([#302](https://github.com/fishaudio/fish-audio-python/issues/302)) ([d0aff66](https://github.com/fishaudio/fish-audio-python/commit/d0aff66077e0623cd5310f9f84b8d0e73f33330f))
* **asr:** verbatim and diarization_mode for transcribe-stream-2 ([#300](https://github.com/fishaudio/fish-audio-python/issues/300)) ([e510225](https://github.com/fishaudio/fish-audio-python/commit/e510225d061c8e0c3a1d7c94af65e1c39dbc6cd8))


### Bug Fixes

* **core:** ignore a single leading UTF-8 BOM in SSEDecoder ([#299](https://github.com/fishaudio/fish-audio-python/issues/299)) ([febf613](https://github.com/fishaudio/fish-audio-python/commit/febf61329c837abb235e2f2a26ec5d12847dfaf4))
* refuse NaN and Infinity in JSON request bodies ([#305](https://github.com/fishaudio/fish-audio-python/issues/305)) ([16458f6](https://github.com/fishaudio/fish-audio-python/commit/16458f63447f64421d04b9e6c864d4ac6978d23d))


### Documentation

* say realtime verbatim is set at session start ([#308](https://github.com/fishaudio/fish-audio-python/issues/308)) ([98f0978](https://github.com/fishaudio/fish-audio-python/commit/98f0978afed6c0afd7f33e4467abb2da5863152f))

## [1.19.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.18.1...fish-audio-sdk-v1.19.0) (2026-12-18)


### Features

* transfer post-dial digits and connected tone, campaign excluded dates, prosody normalize_loudness ([#296](https://github.com/fishaudio/fish-audio-python/issues/296)) ([1e36cd0](https://github.com/fishaudio/fish-audio-python/commit/1e36cd00363b372d738bdaf250aa891ddec8c725))


### Bug Fixes

* voice-agent docstring example reads live audio, so agent_speaking does not fail at session end ([#298](https://github.com/fishaudio/fish-audio-python/issues/298)) ([6c6e1ad](https://github.com/fishaudio/fish-audio-python/commit/6c6e1adc6716a4bde8bacc8eab1b869bf9a6f773))

## [1.18.1](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.18.0...fish-audio-sdk-v1.18.1) (2026-12-17)


### Documentation

* one-time token retries in the dev table, and clearer doc comments ([#294](https://github.com/fishaudio/fish-audio-python/issues/294)) ([ce2aafd](https://github.com/fishaudio/fish-audio-python/commit/ce2aafd93b71723763adda26f018a0d5d6661ad5))

## [1.18.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.17.0...fish-audio-sdk-v1.18.0) (2026-12-17)


### Features

* **agents:** campaigns, do-not-call list and batch session delete ([#290](https://github.com/fishaudio/fish-audio-python/issues/290)) ([cade401](https://github.com/fishaudio/fish-audio-python/commit/cade40108163f6c22eef18610d1c841434990e98))
* **duplex:** audio-only turn detection ([#289](https://github.com/fishaudio/fish-audio-python/issues/289)) ([af25830](https://github.com/fishaudio/fish-audio-python/commit/af25830c820f385334c65ad56d4eec9ce5e69414))
* **duplex:** set and update transcription keyterms ([#291](https://github.com/fishaudio/fish-audio-python/issues/291)) ([8f2c147](https://github.com/fishaudio/fish-audio-python/commit/8f2c147c74d682259f277ae676af4515f043cdcf))


### Bug Fixes

* **legacy:** close the streamed HTTP response in Session.tts on error and on early stop ([#287](https://github.com/fishaudio/fish-audio-python/issues/287)) ([20dd39f](https://github.com/fishaudio/fish-audio-python/commit/20dd39f66240e6e2195f51d00da7221b351c4872))


### Documentation

* on s3-pro-free, latency "low" runs at balanced latency ([#292](https://github.com/fishaudio/fish-audio-python/issues/292)) ([2323360](https://github.com/fishaudio/fish-audio-python/commit/232336001586e9ce7e4fb19a655d492c442074a8))
* **types:** list the voice states the API returns ([#293](https://github.com/fishaudio/fish-audio-python/issues/293)) ([b4cd3f0](https://github.com/fishaudio/fish-audio-python/commit/b4cd3f0e7edbd7b30477ab97cd8089118d771183))

## [1.17.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.16.0...fish-audio-sdk-v1.17.0) (2026-12-15)


### Features

* **agents:** set a custom LLM endpoint's response timeout (llm.custom.response_timeout_ms) ([#284](https://github.com/fishaudio/fish-audio-python/issues/284)) ([ab592fb](https://github.com/fishaudio/fish-audio-python/commit/ab592fbd10253373d94ea4caff9c5aa7485a0eb2))
* **voices:** return the paging fields of the voice list (has_more, total_is_exact, window_limited, max_offset, accessible_upper_bound) ([#285](https://github.com/fishaudio/fish-audio-python/issues/285)) ([c2c5893](https://github.com/fishaudio/fish-audio-python/commit/c2c58932e5831d0179a2e9658af408573895f406))


### Bug Fixes

* keep the API key and webhook signing secrets out of traceback locals ([#286](https://github.com/fishaudio/fish-audio-python/issues/286)) ([594ea3e](https://github.com/fishaudio/fish-audio-python/commit/594ea3e62db6757ef7f3331e5ebfb3eb801ba226))


### Documentation

* **agents:** regenerate from the API spec (realtime open to every team, deleted disclosure clip) ([#283](https://github.com/fishaudio/fish-audio-python/issues/283)) ([75191eb](https://github.com/fishaudio/fish-audio-python/commit/75191eb800dedb273c0e2dacec086b6f4a659fd7))
* link the Duplex module docstring to pages a reader can open ([#281](https://github.com/fishaudio/fish-audio-python/issues/281)) ([0da5720](https://github.com/fishaudio/fish-audio-python/commit/0da5720a8907dcce5ca018a1b33207d9d267d0f7))

## [1.16.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.15.0...fish-audio-sdk-v1.16.0) (2026-12-14)


### Features

* add the Duplex API Converse (client.duplex.converse) ([#278](https://github.com/fishaudio/fish-audio-python/issues/278)) ([6c181d4](https://github.com/fishaudio/fish-audio-python/commit/6c181d4bcb4bae30a49e997a925d0464b5da6158))
* **agents:** disclosure clips, the call.llm_fallback webhook and callback fields on sessions ([#277](https://github.com/fishaudio/fish-audio-python/issues/277)) ([6aa249f](https://github.com/fishaudio/fish-audio-python/commit/6aa249f75c40dd0d4c4640932e10bb15d52f3f37))
* mint ephemeral tokens with client.auth.tokens.create ([#276](https://github.com/fishaudio/fish-audio-python/issues/276)) ([737cc54](https://github.com/fishaudio/fish-audio-python/commit/737cc5478c8be0df47732c5974af95d3f8f5c05c))


### Documentation

* hide private names from the Python API reference ([#273](https://github.com/fishaudio/fish-audio-python/issues/273)) ([8b904f4](https://github.com/fishaudio/fish-audio-python/commit/8b904f464ba4faf6a86fe08613925252784cb854))

## [1.15.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.14.1...fish-audio-sdk-v1.15.0) (2026-12-11)


### Features

* `voices.create`, `voices.update`, `voices.delete` and `asr.transcribe` now run on the same request code as the other calls. The request sent and the result returned are the same as in 1.14.1, and the SDK still sends each of them only once, whatever `max_retries` says ([#268](https://github.com/fishaudio/fish-audio-python/issues/268)) ([112f6bd](https://github.com/fishaudio/fish-audio-python/commit/112f6bdb49b498a55e497fcc0f6a83281001f627))
* text to speech (`tts.convert`, `tts.stream`, `tts.convert_with_timestamps`, `tts.stream_with_timestamps`) now runs on the same request code as the other calls. The request sent and the audio returned are the same as in 1.14.1, audio still arrives chunk by chunk, and the SDK still sends it only once, whatever `max_retries` says ([#270](https://github.com/fishaudio/fish-audio-python/issues/270)) ([70d6a78](https://github.com/fishaudio/fish-audio-python/commit/70d6a78ecc846583d791b8538875c4fcb42b243e))
* the message of a lost connection on a write now says what to do for that kind of call (created / updated / deleted / billed / keyed). This changes the message of every write, `client.agents` and `client.request()` included: their old ending "The API may have processed the request: check before you send it again." is replaced by the sentence for the kind, or by one that names the method and path. Text to speech, `asr.transcribe` and the voice writes get a note for the first time; for text to speech also when the connection breaks between audio chunks. Message text only: the error classes, `__cause__` and `trace_id` are unchanged. If you match error messages exactly, update those matches ([#270](https://github.com/fishaudio/fish-audio-python/issues/270)) ([70d6a78](https://github.com/fishaudio/fish-audio-python/commit/70d6a78ecc846583d791b8538875c4fcb42b243e))


### Documentation

* say the lost-connection sentence each call really gives ([#272](https://github.com/fishaudio/fish-audio-python/issues/272)) ([ea3014a](https://github.com/fishaudio/fish-audio-python/commit/ea3014ae34cd0128a17c2833fd505e3b7be47c34))

## [1.14.1](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.14.0...fish-audio-sdk-v1.14.1) (2026-12-11)


### Bug Fixes

* **agents:** header values in responses are masked ([#266](https://github.com/fishaudio/fish-audio-python/issues/266)) ([a2bcc14](https://github.com/fishaudio/fish-audio-python/commit/a2bcc14175f92bf8d6689a2bba2116a8233901f3))


### Documentation

* fix the upgrade-guide link on the reference overview ([#264](https://github.com/fishaudio/fish-audio-python/issues/264)) ([9ae223f](https://github.com/fishaudio/fish-audio-python/commit/9ae223f8d17b9bbe278a3c2c23badfd5e64bc6c3))

## [1.14.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.13.1...fish-audio-sdk-v1.14.0) (2026-12-11)


### Features

* account.get_package goes through the shared core and is sent again on 408, 429, 5xx and a lost connection ([#259](https://github.com/fishaudio/fish-audio-python/issues/259)) ([595a844](https://github.com/fishaudio/fish-audio-python/commit/595a8440cad273f3ae03bc1668aef6d714a6af6f))
* agents.background_sounds.get_preview ([#252](https://github.com/fishaudio/fish-audio-python/issues/252)) ([e33dce2](https://github.com/fishaudio/fish-audio-python/commit/e33dce2e5d8c65fbc40dd4f5f201974797437380))
* mask credentials when a response is printed ([#254](https://github.com/fishaudio/fish-audio-python/issues/254)) ([ac80fbd](https://github.com/fishaudio/fish-audio-python/commit/ac80fbdc27eb2a111718cf275ed13ac8101cd3ed))
* RequestOptions also takes the ElevenLabs option names and a plain dict ([#263](https://github.com/fishaudio/fish-audio-python/issues/263)) ([bda29f7](https://github.com/fishaudio/fish-audio-python/commit/bda29f73752239df8b744e8c26e67c780133fb6c))
* voices.list, voices.get and account.get_credits go through the shared core and are sent again on 408, 429, 5xx and a lost connection ([#261](https://github.com/fishaudio/fish-audio-python/issues/261)) ([8da52ed](https://github.com/fishaudio/fish-audio-python/commit/8da52edb07794eedc74b3d8f069d0c3efdbcfe33))


### Documentation

* **dev:** status errors page: a wait of more than 60 s fails at once ([#262](https://github.com/fishaudio/fish-audio-python/issues/262)) ([f1b588a](https://github.com/fishaudio/fish-audio-python/commit/f1b588a0d9324b01534930f1c3159c524f3f682e))
* **dev:** status errors page: the Go column for the Agent API ([#257](https://github.com/fishaudio/fish-audio-python/issues/257)) ([02fbbeb](https://github.com/fishaudio/fish-audio-python/commit/02fbbebed377291bdbd8002135c8bd0ec520620e))
* keep docstring continuation lines out of the reference's argument list ([#249](https://github.com/fishaudio/fish-audio-python/issues/249)) ([64d8c74](https://github.com/fishaudio/fish-audio-python/commit/64d8c749b6e73f4db7195dbbd847c228a0267a66))

## [1.13.1](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.13.0...fish-audio-sdk-v1.13.1) (2026-12-10)


### Bug Fixes

* encode voice ids, keep the key out of legacy errors, raise APIError on a non-JSON 200 in the older calls ([#256](https://github.com/fishaudio/fish-audio-python/issues/256)) ([dcd3f97](https://github.com/fishaudio/fish-audio-python/commit/dcd3f976dfda2111bed31a93def72657d70baa47))
* name the operation in non-JSON, list and redirect error messages, without the target's credentials ([#258](https://github.com/fishaudio/fish-audio-python/issues/258)) ([7ef550d](https://github.com/fishaudio/fish-audio-python/commit/7ef550d61f239fd98080db16b4e0c246bd12469a))


### Documentation

* **dev:** README examples also cover docs/guide.md ([#251](https://github.com/fishaudio/fish-audio-python/issues/251)) ([98396c6](https://github.com/fishaudio/fish-audio-python/commit/98396c6b15974d7e446dd221b1fa2e3b54007fe9))
* **dev:** status errors page: status to error type, target names, what is sent again ([#253](https://github.com/fishaudio/fish-audio-python/issues/253)) ([6b907ad](https://github.com/fishaudio/fish-audio-python/commit/6b907ad2451534f2a29fd421cef87752d3e4cb0c))
* short README; the full guide moves to docs/guide.md ([#248](https://github.com/fishaudio/fish-audio-python/issues/248)) ([7cacadd](https://github.com/fishaudio/fish-audio-python/commit/7cacadda12cfa59e8c63bed8ba47acf85224252a))

## [1.13.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.12.1...fish-audio-sdk-v1.13.0) (2026-12-09)


### Features

* **agents:** all Agent API operations in client.agents, and tests.batches.wait() ([#242](https://github.com/fishaudio/fish-audio-python/issues/242)) ([bbdf7cb](https://github.com/fishaudio/fish-audio-python/commit/bbdf7cbe63252132a3ef25f94346104ea52dc042))
* client.request() calls any API path directly, with the client's key, retries and errors ([#241](https://github.com/fishaudio/fish-audio-python/issues/241)) ([1843717](https://github.com/fishaudio/fish-audio-python/commit/1843717df0661267959bfd231f5ec30cc6d773ac))
* **webhooks:** unwrap() and verify() in fishaudio.webhooks check that webhook, inbound-call and webhook-tool requests come from Fish Audio ([#240](https://github.com/fishaudio/fish-audio-python/issues/240)) ([d24c505](https://github.com/fishaudio/fish-audio-python/commit/d24c505b1a59a871cbfbe3c5ad74d4f95c608130))


### Bug Fixes

* **docs:** escape what MDX reads as code in the reference pages ([#247](https://github.com/fishaudio/fish-audio-python/issues/247)) ([6a1d07d](https://github.com/fishaudio/fish-audio-python/commit/6a1d07d22ccf8fbfdb4fea194437a81a46e56610))


### Documentation

* **readme:** how to rotate a webhook secret, refuse an inbound call and serve webhooks and tools on one route; the first agent example ends its session in a separate step ([#246](https://github.com/fishaudio/fish-audio-python/issues/246)) ([bf9cde5](https://github.com/fishaudio/fish-audio-python/commit/bf9cde551b566beaab3b0a57ef44a99094c43bf6))
* **readme:** render the same on PyPI as on GitHub, link docs pages directly ([#244](https://github.com/fishaudio/fish-audio-python/issues/244)) ([a8e0600](https://github.com/fishaudio/fish-audio-python/commit/a8e0600b6fe0e9c3d342b89063a26ae4b8198ceb))
* **types:** keep each default on its parameter's entry in the generated reference ([#243](https://github.com/fishaudio/fish-audio-python/issues/243)) ([fa6f6f3](https://github.com/fishaudio/fish-audio-python/commit/fa6f6f31a4cea1f27e6ea73727aa253bdd00c238))

## [1.12.1](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.12.0...fish-audio-sdk-v1.12.1) (2026-12-09)


### Bug Fixes

* **docs:** rewrite the README's HTML comments as MDX comments when copying to the docs site ([#230](https://github.com/fishaudio/fish-audio-python/issues/230)) ([e54d958](https://github.com/fishaudio/fish-audio-python/commit/e54d9586966ed6f5d03a1841d39255f15a639db1))
* opus output uses the automatic bitrate by default; a title search lists the best match first ([#239](https://github.com/fishaudio/fish-audio-python/issues/239)) ([14866fc](https://github.com/fishaudio/fish-audio-python/commit/14866fcb48bd77cdb9ee0fa1ea695f09c80eac53))
* **utils:** reap mpv process when closing stdin raises OSError ([#235](https://github.com/fishaudio/fish-audio-python/issues/235)) ([043d7b2](https://github.com/fishaudio/fish-audio-python/commit/043d7b288addd37a2d805565d4fabf0be6b2343a))
* **utils:** stop mpv when stream() is interrupted ([#236](https://github.com/fishaudio/fish-audio-python/issues/236)) ([e057665](https://github.com/fishaudio/fish-audio-python/commit/e05766550656d1c7cdee55e61f5bf997e23c93ea))


### Documentation

* **dev:** where each cross-SDK rule belongs, and the first shared pages ([#233](https://github.com/fishaudio/fish-audio-python/issues/233)) ([6add6cc](https://github.com/fishaudio/fish-audio-python/commit/6add6cc6d375dd72a08c606752b7fe3bb071413b))
* **readme:** examples run as written in the daily examples check ([#232](https://github.com/fishaudio/fish-audio-python/issues/232)) ([c4e20c9](https://github.com/fishaudio/fish-audio-python/commit/c4e20c98e057b6284af1ef8477f3b04b81810502))
* **readme:** mark the blocks the daily examples check cannot run as written ([#223](https://github.com/fishaudio/fish-audio-python/issues/223)) ([e5b5bb3](https://github.com/fishaudio/fish-audio-python/commit/e5b5bb3ca939026b1f956b61dcdf654aa589ef35))
* s2.1-pro-free is replaced by s3-pro-free, not served by it ([#237](https://github.com/fishaudio/fish-audio-python/issues/237)) ([99268b7](https://github.com/fishaudio/fish-audio-python/commit/99268b7eece8bcf0d73100a4e1f441635de0c1d0))
* say what RequestOptions.max_retries and the WebSocket ping options really do ([#229](https://github.com/fishaudio/fish-audio-python/issues/229)) ([78f53b5](https://github.com/fishaudio/fish-audio-python/commit/78f53b562f2509f10538c7c0b8286a59fa36493c))

## [1.12.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.11.0...fish-audio-sdk-v1.12.0) (2026-12-06)


### Features

* **asr:** transcribe-stream-2 is the default realtime model, and a warning when another model serves the session ([#228](https://github.com/fishaudio/fish-audio-python/issues/228)) ([4722635](https://github.com/fishaudio/fish-audio-python/commit/47226353c891e886efff1dd768ef043755183dd0))


### Documentation

* **asr:** transcribe-stream-2 is the recommended realtime model ([#226](https://github.com/fishaudio/fish-audio-python/issues/226)) ([18d366b](https://github.com/fishaudio/fish-audio-python/commit/18d366b139471850ae93026cfa16135941482c08))

## [1.11.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.10.0...fish-audio-sdk-v1.11.0) (2026-12-05)


### Features

* **asr:** transcribe-stream-2 with text_format, primary_speaker and language_hints ([#201](https://github.com/fishaudio/fish-audio-python/issues/201)) ([188708e](https://github.com/fishaudio/fish-audio-python/commit/188708e473ca4252ef856cdabd5f614f814ba4ae))
* **tts:** flush realtime text when the source pauses after a sentence ([#222](https://github.com/fishaudio/fish-audio-python/issues/222)) ([86afc10](https://github.com/fishaudio/fish-audio-python/commit/86afc10e4399a2504aba8fed66828444e6f0a1a0))


### Bug Fixes

* **asr:** a realtime session that closes before session_done raises; sync close() works from any thread ([#221](https://github.com/fishaudio/fish-audio-python/issues/221)) ([935a3cb](https://github.com/fishaudio/fish-audio-python/commit/935a3cba8becfed72a7f6f64a80dfec97a7029a6))
* **asr:** async aclose() returns promptly when the server stops reading or the event buffer is full ([#225](https://github.com/fishaudio/fish-audio-python/issues/225)) ([20fc92e](https://github.com/fishaudio/fish-audio-python/commit/20fc92ea29bf4bbb083a8e37b9529085fd393999))
* **tts:** close a realtime stream from another thread or task ([#224](https://github.com/fishaudio/fish-audio-python/issues/224)) ([2457324](https://github.com/fishaudio/fish-audio-python/commit/2457324fd801274afb6969fe053c133f32c1b531))


### Documentation

* **readme:** handle realtime transcription errors, and stream speech with AsyncFishAudio ([#219](https://github.com/fishaudio/fish-audio-python/issues/219)) ([e100f9d](https://github.com/fishaudio/fish-audio-python/commit/e100f9d5b3467689d6a6c1bb17707df6d83a041d))

## [1.10.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.9.1...fish-audio-sdk-v1.10.0) (2026-12-05)


### Features

* **errors:** one error family for every call, with trace id and error code ([#217](https://github.com/fishaudio/fish-audio-python/issues/217)) ([0f6bd0c](https://github.com/fishaudio/fish-audio-python/commit/0f6bd0ccad5846584eeead745bf0ea34915a1b7a))

## [1.9.1](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.9.0...fish-audio-sdk-v1.9.1) (2026-12-04)


### Bug Fixes

* **tts:** give the realtime TTS connection one owner ([#213](https://github.com/fishaudio/fish-audio-python/issues/213)) ([2cdf163](https://github.com/fishaudio/fish-audio-python/commit/2cdf1630f71963f856c669018c87b53b38e11401))
* **websocket:** accept the API's audio messages under httpx-ws 0.10 ([#215](https://github.com/fishaudio/fish-audio-python/issues/215)) ([05ea8be](https://github.com/fishaudio/fish-audio-python/commit/05ea8be0b9dd088282910ab64b8ed8d8fdea0d8e))

## [1.9.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.8.1...fish-audio-sdk-v1.9.0) (2026-12-03)


### Features

* **asr:** send the Pro model options from transcribe() ([#209](https://github.com/fishaudio/fish-audio-python/issues/209)) ([65846ae](https://github.com/fishaudio/fish-audio-python/commit/65846ae37536e1c06630bbcba7ceb96923da9bea))
* **asr:** warn when a transcription is sent without a model ([#208](https://github.com/fishaudio/fish-audio-python/issues/208)) ([8784f88](https://github.com/fishaudio/fish-audio-python/commit/8784f88ac92b2bd79584b36248e3cb1ac64bac2f))
* **tts:** add language option for text normalization ([#210](https://github.com/fishaudio/fish-audio-python/issues/210)) ([55df986](https://github.com/fishaudio/fish-audio-python/commit/55df9867805ce85eacfeb2dcdca18b9b69d86752))


### Bug Fixes

* **errors:** keep validation entries' input out of error messages and bound them to one line ([#211](https://github.com/fishaudio/fish-audio-python/issues/211)) ([3318a39](https://github.com/fishaudio/fish-audio-python/commit/3318a394003607d19aeadbea84e89b3ee47b6fa9))
* py.typed, error pickling and messages, stream() typing, and doc fixes ([#206](https://github.com/fishaudio/fish-audio-python/issues/206)) ([1ff9170](https://github.com/fishaudio/fish-audio-python/commit/1ff9170b367662fd6ef8f32ed9c6b2565f21442d))

## [1.8.1](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.8.0...fish-audio-sdk-v1.8.1) (2026-12-02)


### Bug Fixes

* **tts:** accept latency "low"; save to a file first in the README quick start ([#204](https://github.com/fishaudio/fish-audio-python/issues/204)) ([01a82d2](https://github.com/fishaudio/fish-audio-python/commit/01a82d2503e36a843b5935ae36d74c3995aac454))

## [1.8.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.7.0...fish-audio-sdk-v1.8.0) (2026-12-02)


### Features

* **errors:** expose response headers on APIError ([#188](https://github.com/fishaudio/fish-audio-python/issues/188)) ([47a9c09](https://github.com/fishaudio/fish-audio-python/commit/47a9c090491d96a1baf0c1a40ff988074f930a4e))
* expose response headers on streams and results ([#190](https://github.com/fishaudio/fish-audio-python/issues/190)) ([573a0da](https://github.com/fishaudio/fish-audio-python/commit/573a0da6be784c10a48d055a583dc1fa687a2bf8))
* **tts:** add s3-pro and make it the default model ([#199](https://github.com/fishaudio/fish-audio-python/issues/199)) ([df37ced](https://github.com/fishaudio/fish-audio-python/commit/df37ced769138324d441b970420d32da8adbec50))
* **websocket:** accept additional handshake headers in WebSocketOptions ([#186](https://github.com/fishaudio/fish-audio-python/issues/186)) ([5b364b6](https://github.com/fishaudio/fish-audio-python/commit/5b364b6cc906343eb49fa54ba061871f0829cad5))


### Bug Fixes

* raise APIError for every error response body ([#196](https://github.com/fishaudio/fish-audio-python/issues/196)) ([f8c5c71](https://github.com/fishaudio/fish-audio-python/commit/f8c5c715155351785960076c6fac55cd7499a3a9))
* warn when a retiring model (s1, transcribe-1) is used ([#179](https://github.com/fishaudio/fish-audio-python/issues/179)) ([7994959](https://github.com/fishaudio/fish-audio-python/commit/7994959cdc6cdc2d129333fe116a265e54ecbb66))


### Documentation

* name s3-pro-free as the free tier and correct retirement targets ([#203](https://github.com/fishaudio/fish-audio-python/issues/203)) ([4de221f](https://github.com/fishaudio/fish-audio-python/commit/4de221fdd4c4328fcac486a2f549ca898acfe26c))

## [1.7.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.6.0...fish-audio-sdk-v1.7.0) (2026-11-27)


### Features

* send User-Agent fish-audio-python/&lt;version&gt; and append a caller's value ([#182](https://github.com/fishaudio/fish-audio-python/issues/182)) ([913f417](https://github.com/fishaudio/fish-audio-python/commit/913f417a8e219df29340325e6c42b68aeea982c1))


### Bug Fixes

* a per-call header replaces the SDK's header whatever its case ([#187](https://github.com/fishaudio/fish-audio-python/issues/187)) ([6156ed1](https://github.com/fishaudio/fish-audio-python/commit/6156ed1eb475f78849119bfd1fb6b8718aec8f9c))
* annotate the headers dict so the type check passes ([#192](https://github.com/fishaudio/fish-audio-python/issues/192)) ([bcae77a](https://github.com/fishaudio/fish-audio-python/commit/bcae77a8b9a069116972d76c462c8b3190441ac1))
* ignore whitespace around the API key ([#189](https://github.com/fishaudio/fish-audio-python/issues/189)) ([afb406a](https://github.com/fishaudio/fish-audio-python/commit/afb406aac3234ea845a8fa3ba0302346f86c3728))


### Documentation

* fix the async realtime example in the README ([#193](https://github.com/fishaudio/fish-audio-python/issues/193)) ([919cf78](https://github.com/fishaudio/fish-audio-python/commit/919cf7881c0aa8c4cd8d3073582d6929bd00718e))

## [1.6.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.5.0...fish-audio-sdk-v1.6.0) (2026-11-25)


### Features

* **tts:** add text-to-speech with word-level timestamps ([#173](https://github.com/fishaudio/fish-audio-python/issues/173)) ([e23dd10](https://github.com/fishaudio/fish-audio-python/commit/e23dd1072b40cb14f6f54c9d7abf8539d964378d))

## [1.5.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.4.0...fish-audio-sdk-v1.5.0) (2026-11-24)


### Features

* **asr:** add realtime speech-to-text ([#170](https://github.com/fishaudio/fish-audio-python/issues/170)) ([6a604bd](https://github.com/fishaudio/fish-audio-python/commit/6a604bd799a0e0eb3b87537f7e19a8d90766fb4c))


### Bug Fixes

* correct install package name to fish-audio-sdk ([#171](https://github.com/fishaudio/fish-audio-python/issues/171)) ([a850a08](https://github.com/fishaudio/fish-audio-python/commit/a850a081479c061d568ce07eb61cab757d5c0868))
* **tts:** stream HTTP audio incrementally instead of buffering the full response ([#168](https://github.com/fishaudio/fish-audio-python/issues/168)) ([733d92c](https://github.com/fishaudio/fish-audio-python/commit/733d92ceeda42caa068f03f3fabd23a2d42aa5e7))
* use shutil.which so play() and stream() work on Windows ([#163](https://github.com/fishaudio/fish-audio-python/issues/163)) ([8575af8](https://github.com/fishaudio/fish-audio-python/commit/8575af809a346eb2047a04e3ba1f769b2d5463bc))


### Documentation

* replace README banner with brand-consistent light and dark artwork ([#169](https://github.com/fishaudio/fish-audio-python/issues/169)) ([43660b3](https://github.com/fishaudio/fish-audio-python/commit/43660b3ff7562b66bee249a9dc495621c8efa9db))

## [1.4.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.3.0...fish-audio-sdk-v1.4.0) (2026-10-31)


### Features

* **types:** accept s2.1-pro-free and drama-3 in Model; README examples and UTM link (FISH-1664) ([#166](https://github.com/fishaudio/fish-audio-python/issues/166)) ([539b409](https://github.com/fishaudio/fish-audio-python/commit/539b409dadec7a77954b94ed2513ddf45b1d3579))


### Bug Fixes

* **asr:** keep language, request_id and speaker_turns in ASRResponse ([#165](https://github.com/fishaudio/fish-audio-python/issues/165)) ([49592bc](https://github.com/fishaudio/fish-audio-python/commit/49592bcb24982e5c91f7d1176e4c2ddfcb7c4007))
* **tts:** support s2.1 model names ([#162](https://github.com/fishaudio/fish-audio-python/issues/162)) ([4481509](https://github.com/fishaudio/fish-audio-python/commit/448150989781e6f91c3ca9f6cc59711a87df8130))
* **websocket:** drain httpx-ws reader thread before closing sync sessions ([#164](https://github.com/fishaudio/fish-audio-python/issues/164)) ([1418add](https://github.com/fishaudio/fish-audio-python/commit/1418addec092b2f43b37e6f255789967c02b9bd9))

## [1.3.0](https://github.com/fishaudio/fish-audio-python/compare/fish-audio-sdk-v1.2.0...fish-audio-sdk-v1.3.0) (2026-03-10)


### Features

* add advanced generation parameters to TTSConfig and update related tests ([#85](https://github.com/fishaudio/fish-audio-python/issues/85)) ([6cb173c](https://github.com/fishaudio/fish-audio-python/commit/6cb173c1808de8f15fede8d194408f158bf3ae51))
* add Dependabot configuration for daily updates ([07884da](https://github.com/fishaudio/fish-audio-python/commit/07884dafba09112c676cc97075f5eb56cfaf23ee))
* add integration tests for ASR functionality using sample audio files ([#120](https://github.com/fishaudio/fish-audio-python/issues/120)) ([cc912a6](https://github.com/fishaudio/fish-audio-python/commit/cc912a673dc1439aedf416af5a282a4c5c73d96e))
* Add py.typed for better type hinting ([#27](https://github.com/fishaudio/fish-audio-python/issues/27)) ([a51d0b9](https://github.com/fishaudio/fish-audio-python/commit/a51d0b9c399421a5ff31eb9e1206d63d4defe6d0))
* add release token to release-please action in python.yml ([#106](https://github.com/fishaudio/fish-audio-python/issues/106)) ([bf53815](https://github.com/fishaudio/fish-audio-python/commit/bf53815221a357cb5627cbaa38dbf937ce8671e3))
* add release-please configuration and version manifest ([#105](https://github.com/fishaudio/fish-audio-python/issues/105)) ([de11000](https://github.com/fishaudio/fish-audio-python/commit/de110000ba66a02602264c5140fd94a00713e0aa))
* add s2-pro to sdk ([#124](https://github.com/fishaudio/fish-audio-python/issues/124)) ([9b5e658](https://github.com/fishaudio/fish-audio-python/commit/9b5e65878f6eac0dc741d4050befaf73a73f7a42))
* add test for unknown model name handling in TTS client ([#121](https://github.com/fishaudio/fish-audio-python/issues/121)) ([130ce8a](https://github.com/fishaudio/fish-audio-python/commit/130ce8a5f20d90d244626f91e074c17ac1033bcb))
* add tests for testing all wss model backends ([#53](https://github.com/fishaudio/fish-audio-python/issues/53)) ([87e6b65](https://github.com/fishaudio/fish-audio-python/commit/87e6b65511c29aaef37c07e876db2e75c18c4b7e))
* add WebSocketErr exception to the API ([#28](https://github.com/fishaudio/fish-audio-python/issues/28)) ([864863c](https://github.com/fishaudio/fish-audio-python/commit/864863c7bc35a22b7a7b602c7c88febf6bcf5767))
* add WebSocketOptions for configurable WebSocket connections ([#48](https://github.com/fishaudio/fish-audio-python/issues/48)) ([6f9ab7b](https://github.com/fishaudio/fish-audio-python/commit/6f9ab7b3f480b8e1b24504b3116d27f413e553ae))
* api reference docs pipeline ([#30](https://github.com/fishaudio/fish-audio-python/issues/30)) ([c1153d8](https://github.com/fishaudio/fish-audio-python/commit/c1153d8c1d2719f73b9d0540d6ae958ced070142))
* implement v1 sdk ([#29](https://github.com/fishaudio/fish-audio-python/issues/29)) ([54bc101](https://github.com/fishaudio/fish-audio-python/commit/54bc10162b97fa366eafb214611ebc743e64a72c))
* integrate poe for task management in CI/CD workflows ([#110](https://github.com/fishaudio/fish-audio-python/issues/110)) ([daf00fe](https://github.com/fishaudio/fish-audio-python/commit/daf00fe4f10b96e4a005351e78f08a17f543052f))
* mark all integration tests as flaky with auto-retry ([#87](https://github.com/fishaudio/fish-audio-python/issues/87)) ([3c2f829](https://github.com/fishaudio/fish-audio-python/commit/3c2f8296ea493f06d10e140a393542b9208b7e54))
* model 1 6 supported and more control parameters ([#20](https://github.com/fishaudio/fish-audio-python/issues/20)) ([34c7866](https://github.com/fishaudio/fish-audio-python/commit/34c7866bcf5ff8e812645ab98b469994fb573031))
* prepare v1.0.0 release ([#42](https://github.com/fishaudio/fish-audio-python/issues/42)) ([88ac9b5](https://github.com/fishaudio/fish-audio-python/commit/88ac9b5f1fafa3907891201215ca3361ade885be))
* QoL and account related APIs ([1eeb4d3](https://github.com/fishaudio/fish-audio-python/commit/1eeb4d3d538062ed1fd425a2bac81ccca52507a7))
* replace mypy with ty ([#73](https://github.com/fishaudio/fish-audio-python/issues/73)) ([3ac2b9d](https://github.com/fishaudio/fish-audio-python/commit/3ac2b9daf4b3de887adba3d839fc4005cfd7a5d0))
* update environment for release workflow in python.yml ([#32](https://github.com/fishaudio/fish-audio-python/issues/32)) ([501bef6](https://github.com/fishaudio/fish-audio-python/commit/501bef6905094926d2051a552be8e518b2684840))
* update project description for clarity ([773183c](https://github.com/fishaudio/fish-audio-python/commit/773183c4896de0bcffe963411b1c8a0c7ff8d3ad))


### Bug Fixes

* allow non `s` prefixed models to fail websocket integration tests ([#71](https://github.com/fishaudio/fish-audio-python/issues/71)) ([6a2a289](https://github.com/fishaudio/fish-audio-python/commit/6a2a28924e61faa14fd85fac9d1524ca1048bad3))
* correct visibility option ([#97](https://github.com/fishaudio/fish-audio-python/issues/97)) ([69572df](https://github.com/fishaudio/fish-audio-python/commit/69572dfaef5db7b9b2c823ded93d4f80a0a74a7d))
* ensure user agent is consistent across http/websockets ([#65](https://github.com/fishaudio/fish-audio-python/issues/65)) ([203ee04](https://github.com/fishaudio/fish-audio-python/commit/203ee04bcaef9421c46334bdd4a0917105482a27))
* rename the API parameter self to self_only to avoid python conflict ([#21](https://github.com/fishaudio/fish-audio-python/issues/21)) ([ff8aa73](https://github.com/fishaudio/fish-audio-python/commit/ff8aa7365c1fd1ecf7dfc27af5b48ae890f503a6))
* update python banner image URL in README ([#72](https://github.com/fishaudio/fish-audio-python/issues/72)) ([ac5f010](https://github.com/fishaudio/fish-audio-python/commit/ac5f010ff4a5fd30bce094586ba1305273bffeb8))


### Documentation

* add contributing guidelines to CONTRIBUTING.md ([#50](https://github.com/fishaudio/fish-audio-python/issues/50)) [skip ci] ([e1b904e](https://github.com/fishaudio/fish-audio-python/commit/e1b904ee631c243d684c4a9fc0319b57892eef84))
* update README to clarify changes in PyPI versioning for Fish Audio Python SDK ([#45](https://github.com/fishaudio/fish-audio-python/issues/45)) [skip ci] ([0f97f6f](https://github.com/fishaudio/fish-audio-python/commit/0f97f6fa835df4779c758ef1c9f278625c19eaa8))
* use GitHub markdown for version notice ([#46](https://github.com/fishaudio/fish-audio-python/issues/46)) [skip ci] ([4e39d0c](https://github.com/fishaudio/fish-audio-python/commit/4e39d0cd04bee7fcac2ecc176814c417a49869b6))
