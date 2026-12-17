# Scene graph on Sancho: use-case plan

Sancho can see people, talk and drive, but it does not know the building: which room it is in, where things are, whose desk is whose, whom it saw where.
The scene graph (repo `scene_graph`, branch `graph-core`) is a layered map of objects, places, rooms and people. It is built once from a Voxeland 3D map, corrected by an operator in a web viewer, and queried by an agent through MCP.
This plan lists what Sancho can do with it, in what order, and how to measure it. Status: proposal, 2026-12-17. Nothing here changes `main`.

Conventions: **ours** = the `scene_graph` repo; **fork** = this repo (branches grow from `scene_graph_ask` = `origin/main` + the ASK_MAP order). Effort: S ≈ 1 week, M = 2–4 weeks, L > 1 month. "Robot copy" = the code on the robot on 2026-12-02. Interfaces are listed in Appendix A.

**The graph today.** The default graph `lab_sam3_lingbot` has 286 objects, 29 places and 2 rooms named `office` and `office_workspace`. It has no people and no owners, and about a third of its objects are unsure (103 of 286). `lab_sam3` has rooms 2.3.6 and 2.3.7, 4 people and 2 `belongs_to` edges. The map covers only these two rooms: the kitchen and the corridors exist in Sancho's topology, not in our graph. The stories below assume Phase 0 is done (rooms renamed, people and owners added in the viewer). Targets outside the two rooms need a new map.

## 1. How it runs

### Two run modes (one mic listener at a time)

| Mode | Runs | Who answers | Limits |
|---|---|---|---|
| **Ask** | the robot's BT launch (`sancho_behavior_tree.launch.py`, which starts `dialog_core` and `sancho_ai`), started from a shell with our `sancho_hri` overlay sourced so that its `sancho_ai` is the fork's; plus our `sancho_ask` | Sancho's dialog; ASK_MAP routes building questions; Spanish | `scripts/robot/README.md` says never to start the BT or `dialog_core` in our sessions, so this needs lab approval (§6 Q2) and a README update. `go_to` stays hidden, or `navigation:=false`, until UC2's guard exists |
| **Voice** | our voice node; no BT, no `dialog_core` | our agent directly; en/es; can drive with `go_to` | No L1 battery behaviour and no docking. below 25 % `go_to` refuses and the voice node says so once (his BT: missions refused at 15 %, docks at 10 %) |

### Where things run and what fails

Robot: Nav2, BT, audio, face pipeline, `people_relay`. PC: agent server, voice node (Whisper, Piper), `sancho_ask`, viewer, `people`, `observe`. Cloud: Claude (our agent) and Sancho's generator LLM.

| Failure | Behaviour |
|---|---|
| Agent or cloud unreachable | Answer within 5 s ("ahora no puedo consultar el mapa"), then the local qwen3.5:9b fallback (14/18), said as "respuesta aproximada" |
| Agent slower than 1.5 s | Filler: "déjame mirar" |
| Wi-Fi lost during `go_to` | Nav2 keeps driving. Voice and viewer stop run on the PC and are lost too, so only the E-stop works. Trips with people have an operator at the E-stop |
| Poor localisation (`/amcl_pose` covariance above 0.05, the IsLocalized limit in Sancho's Nav2 BT) | The briefing says "room unknown", and "aquí" questions ask the user instead of guessing. Today the briefing always states a room |
| Offset between our graph and the Nav2 map | Wrong goals (UC2), wrong rooms for people (UC7), false "moved" flags (UC14). Measured by the frame check (UC2) |

**Known gaps.**
- Nobody serves `logic/get/actual_people` or `logic/get/last_frame`, so `visible_people` is always empty and TAKE_PICTURE always fails.
- Sancho has no object detector, and our graph has no live perception input.
- Nav2's collision monitor only slows the robot (×0.5 within 1.2 m, ×0.2 within 0.65 m). It never stops it.

## 2. Use cases

Ranked by value × feasibility.

| # | Use case | Effort | Phase | Why this rank |
|---|---|---|---|---|
| UC1 | Ask the building | S | 1 | Code already on this branch; every spoken case builds on it |
| UC2 | Take me there | S (voice) / M (BT) | 1 / 2 | Most visible service; `go_to` exists; BT mode adds safety |
| UC3 | Speak my language | S | 1 | Agent side ready; only our voice node changes |
| UC4 | Live window | S | 1 | Makes every other case visible and debuggable |
| UC5 | Who is asking ("mi mesa") | M | 1 (spoken) / 2 (face) | Makes answers personal |
| UC6 | Spoken corrections and reports | M | 1 | Edit tools exist; cheapest way to keep the graph fresh |
| UC7 | "¿Has visto a Jorge?" | L | 2 | Flagship; Sancho knows who and when, we add where |
| UC8 | Consent, "¿qué sabes de mí?", "olvídame" | M | 2 | Required before UC7 leaves the lab bench |
| UC9 | Ask when unsure | M | 1 (offline) / 2 | Targets the main weakness; clear research claim |
| UC10 | Look and fix | M | 3 | Same target as UC9, but the robot does the work |
| UC11 | Take me to a person | S | 3 | UC2 + UC7, no search |
| UC14 | Live graph: missing and moved objects | M (L with new objects) | 3 | Live updates; highest risk |
| Later | UC12 messages and errands, UC13 guided tour | M each | — | Little research for the risk |

### When the graph is wrong (all cases)

Users will hit this failure most often. Rules for the agent and the viewer:
- Answers give their source and age: "según el mapa del 2 de diciembre", "según Ana, ayer".
- Movable classes (chair, cup, laptop, bag) are answered at room level, with the map date.
- "No está aquí" on arrival sets `attrs.status = not_found {by, time}`, offers the next candidate (confidence × distance) and is logged as a failure.
- "Eso no es así" adds the question, the answer and the node ids to a review queue in the viewer. The operator goes through it weekly.
- Answers name only nodes that a tool returned in that turn (checked in §4).
- Metric: user-reported errors per 100 questions in the field week.

### UC1 Ask the building — S
> "Sancho, ¿dónde hay un extintor?" — "Hay uno en la 2.3.7, junto a la puerta."
> "¿Cuántos monitores hay aquí?" — "Unos doce; de dos no estoy seguro."

- **Reuses:** the BT L2 path (`/listen_voice` → `sancho_hri/ai/prompt` → `/play_tts`); ASK_MAP (`commands.json`, `intent_executor.ask_map`, `scene_graph_engine.py`) → `scene_graph/ask_text` → `sancho_ask` → agent; `tests_classification_ask_map.json` (18 cases).
- **Build — fork:** push `scene_graph_ask`; an ASK_MAP template that keeps short lists and doubt words (today the answer is one sentence of at most 30 words). **Robot:** put only `sancho_hri` in a separate overlay, sourced in the shell that launches the BT. The lab's install is never rebuilt. Check with `ros2 node list` that only one `sancho_ai` runs. **Ours:** `sancho.sh` refuses to start a second listener (ask vs voice); Spanish exam questions; `ask_map_eval.py`.
- **Depends on:** lab approval of ask mode (§6 Q2).
- **Risks:**
  - The classifier may route small talk to ASK_MAP.
  - ASK_MAP also covers "pedir ir a un sitio", and the agent has `go_to`. With the BT up, that means two Nav2 clients, and `stop` would cancel docking. So ask mode runs with `go_to` hidden (`SCENE_GRAPH_HIDE_TOOLS`) or with `navigation:=false` until UC2's guard exists.
  - The cloud generator rewrites our answer.
  - Total latency (STT + classifier + agent + generator + TTS) has not been measured.
- **Evaluate:** routing precision/recall on the 18 cases plus 30 new ones (including questions about Sancho himself); the Spanish exam asked directly (not yet scored) vs through `sancho_hri/ai/prompt`; hotword-to-audio p50/p90; facts lost between our answer and the spoken text (`ConversationTurn`).
- **Demo:** lab BT running, viewer forwarded. Ask a question. Then say "La mesa de la ventana es de Ana" (confirmed, UC6): the edit appears in the viewer footer, and "¿Qué hay en la mesa de Ana?" uses it.

### UC2 Take me there — S (voice mode) / M (BT mode)
> "Llévame a la impresora." — "Vamos, sígueme." … "Ya hemos llegado; la impresora está a tu derecha."
> "¿A cuánto está la 2.3.7?" — "Unos 12 metros." / "Sancho, para." — It stops without calling the agent, about 2 s after the phrase (wake word + silence + STT).

- **Reuses:** `scene_graph/go_to`, `scene_graph/stop`, `scene_graph/navigation`, `goals.for_node`; voice STOP phrases; agent memory ("llévame allí"); `mission_action`; `/topology_graph/graph` `AddNode`; `ResolveTargetNode` (label match, any node type); `sim_mock_env`.
- **Build — ours:**
  - Speak on arrival and on failure (nothing listens to `scene_graph/navigation` today); `goal_pose(id)` and `distance(id)` (planner path).
  - Motion rules:
    - `go_to` runs only after an explicit motion request from the current speaker in the same turn.
    - Targets more than 15 m away or in another room need a confirmation ("¿Te llevo a la 2.3.7?").
    - Rooms with `attrs.no_go` (set in the viewer) are refused.
    - `go_to` refuses while `mission_action` is served, unless forced.
    - Battery guard (§1).
  - Three ways to stop, none through the LLM: the E-stop (operator), a STOP button in the viewer → `scene_graph/stop`, and the voice phrase. Voice STOP is a convenience, not a safety function.
  - **BT mode:**
    - Export the target as a live topology node `sg_<slug>` of type `sg`. Roaming only picks `space` nodes; the node is never saved (`SaveGraph`) and is deleted on exit.
    - Send `speak_and_interact` (robot copy) or `move_and_talk` (Jesús's BT), so the battery and hotword priorities apply.
    - `stop` cancels our mission, not every Nav2 goal.
    - `ResolveTargetNode` always sets yaw 0, so the robot turns after arrival.
- **Fork (proposal):** `ResolveTargetNode` accepts `x,y[,yaw]`. That removes the need for the export and for the turn.
- **Depends on:** — (BT mode: the UC1 overlay and §6 Q3)
- **Risks:**
  - Two Nav2 clients: the newest goal wins.
  - Today `scene_graph/stop` also cancels BT docking.
  - `speak_and_interact` runs the legacy `interaction_manager` after arrival and may end in FAILURE.
  - The collision monitor has no stop zone. Ask the navigation owners for a ~0.3 m `stop` polygon in our overlay launch. Until then, trips with people run only with an operator at the E-stop or on teleop.
- **Evaluate:**
  - 20 trips to 10 targets (rooms, desks, objects): success (≤ 1 m; facing the target only in voice mode), time, interventions.
  - Right node for 20 spoken requests (offline with `sim_mock_env` first). 10 questions that are not motion requests → 0 `go_to` calls. Distance answers vs the driven path.
  - Voice stop: time from the end of "para" to zero `cmd_vel`, with the motors running, over 20 trials. Report p50/p95; target 0 misses.
  - Frame check: residual of the graph→map transform at 10 surveyed points (doors, corners), target < 0.2 m. Re-run after any Nav2 map rebuild and report it next to the UC2, UC7 and UC14 results.
  - Baselines: the share of the 20 requests that Sancho's 7 topology labels (`move_and_talk`) can resolve; verbal directions only vs a guided trip (success, time to the target).
  - BT mode: preemption and resume, refusal on low battery.
- **Demo:** "¿Dónde está la mesa de Ana?" → "Llévame allí". The arrow moves in the viewer, then the arrival phrase. Second run: "Sancho, para" halfway.

### UC3 Speak my language — S
> "Sancho, speak English." — "Sure, English from now on." "Where is the printer?" — English answer, English voice. "Habla en español." — back to Spanish.

- **Reuses:** voice node `language`, phrases en/es, Whisper `transcribe(language=…)`; Piper `en_US-lessac`, `es_ES-davefx`; per-request `language` in the agent; `fake_sancho` (WAVs into the mic topic).
- **Build — ours:**
  - A live `language` parameter, plus a switch phrase handled like STOP (no agent call).
  - Both Piper voices loaded and chosen inside our TTS server (PlayTTS fields cannot carry the choice).
  - The preferred language stored on the person node once UC5 knows the speaker.
  - `sancho_ask` takes the language from the request.
  - Exam in Spanish and in mixed languages.
  - Automatic language ID is dropped, because it is weak on 1–2 s utterances.
- **Build — fork:** nothing now. English in Sancho's own dialog would need `sancho_hri` changes (Whisper fixed to `es`, Spanish-only Piper, "Never respond in English"); proposal only.
- **Depends on:** —
- **Risks:** English labels are translated on the fly; voice mode only.
- **Evaluate:** exam en/es/mixed; word error on graph names; switch time < 1 s.
- **Demo:** the story, then `ros2 param get /robot_voice language`.

### UC4 Live window: robot state in the graph and viewer — S
> Viewer card: "Sancho · 2.3.6 · yendo a: impresora · oyó: '¿dónde está…?' · batería 64 % · es". "¿Cuánta batería te queda?" — "Un 64 %."

- **Reuses:** pose node; `agent.attrs` (exists, never written); `scene_graph/navigation`; `scene_graph_robot/voice`; `/battery_state` (0–100 on Sancho: `battery_monitor.py` divides by 100); viewer SSE; `briefing`.
- **Build — ours:**
  - `GraphStore.set_agent_attrs()` (live, not in history).
  - Start `scene_graph_ros` from `robot.launch.py` so that `scene_graph/updates` exists, and publish room changes there.
  - Write battery, goal status and the last turn on the robot row.
  - Viewer: robot card, target line and STOP button (UC2); a briefing line.
  - No kiosk mode: the card is for debugging and demos only.
- **Depends on:** —
- **Risks:** write load (throttle to 0.5 s); heard text is conversation data (keep only the last turn).
- **Evaluate:** event-to-viewer latency < 1 s; room changes vs a hand log over a 10-min drive.
- **Demo:** drive into 2.3.6 and the footer shows "sancho entered 2.3.6"; unplug the charger.

### UC5 Who is asking: "mi mesa" — M
> Ana: "¿Qué hay en mi mesa?" — "En tu mesa de la 2.3.6 hay un monitor y una taza." Jorge: "¿Y en la mía?" — his desk. Unknown speaker: "No te reconozco, ¿cómo te llamas?"

- **Reuses:** BT `speaker_info_json` → `SanchoPrompt.args_json {user_id,user_name}` (`Unknown` when no speaker); `/active_speaker_info`; `things_of`, `belongs_to`.
- **Build — fork:** `ModularAI.on_message` passes `user_name` to ASK_MAP; `SceneGraphEngine` sends `{"question","speaker"}`.
- **Build — ours:**
  - Identity: spoken in Phase 1 ("soy Ana", confirmed, kept for the session); face identity added in Phase 2 with UC7 and UC8.
  - `sancho_ask` and the voice node prepend "Speaker: Ana." to the question.
  - Prompt rule: "my" = the speaker; if the speaker is unknown, ask and never guess. `Unknown` counts as unknown.
  - Edits are authored by the speaker; `faceprint_id` on person nodes, set in the viewer.
  - Agent memory keyed by speaker id, reset after 60 s of silence or when the speaker changes.
- **Depends on:** UC1 (face identity: UC7, UC8)
- **Risks:** wrong speaker when 2 or more people are present (answers say the name back); a spoken identity is easy to fake, so it never unlocks personal history (UC8); face identity needs the face pipeline and DOA running in our sessions (§5).
- **Evaluate:**
  - 5 people × 10 possessive questions, alone and in pairs.
  - Four conditions: no identity, spoken, face, oracle.
  - Metrics: accuracy, extra turns, wrong-person disclosures (target 0).
  - 10 two-speaker sequences: 0 answers that leak or resolve against the other speaker's turn.
- **Demo:** two people ask the same question and each gets their own desk; "esta silla es mía" adds an edge live.

### UC6 Spoken corrections and reports — M
> "El archivador se ha movido a la 2.3.7." — "¿El de la ventana? … Apuntado." "La impresora de la 2.3.6 está rota." Next day: "¿Dónde puedo imprimir?" — "La de la 2.3.6 está rota desde ayer, según Ana." "¿Qué ha cambiado esta semana?"

- **Reuses:** edit tools; `change` table (author, time, before/after); viewer footer and undo; prompt rule "edit only on stated facts".
- **Build — ours:**
  - Author = the speaker (UC5). Until then the author is `unknown`, so in Phase 1 every edit is confirmed.
  - `attrs.status {value, since, by}` with a viewer badge and an expiry.
  - `changes(since, room)` summarising the history.
  - Confirmation for removals and moves.
  - Author-scoped undo (today `undo` reverts the newest batch, whoever made it).
  - Restricted voice tool set: read tools, status/attrs updates and adding edges. No deleting nodes or layers, and no undoing other people's edits; the full set stays in the operator session.
  - Version check on `change` ("Ana cambió esto hace 5 s, ¿lo sobrescribo?").
  - Daily DB snapshot during field weeks.
- **Depends on:** UC1 (UC5 for authors)
- **Risks:** jokes or wrong edits (accept edits only from known members, or confirmed); stale statuses; viewer and voice edits on the same node.
- **Evaluate:** 5 members × 4 corrections: applied exactly (checked in the DB), wrong edits, confirmations. A week later, the share of answers that mention the status.
- **Demo:** "la impresora no funciona" → the footer shows "Ana: printer status out of order" and a red badge; then "¿Qué ha cambiado hoy?".

### UC7 "¿Has visto a Jorge?" — people with history — L
> "¿Has visto a Jorge?" — "Sí, hace veinte minutos en la 2.3.7, cerca de su mesa." "¿Hay alguien en la 2.3.7?" — "Hace 40 minutos había dos personas. ¿Voy a mirar?"

- **Reuses:** `/face_recognitions` (`recognitions[i]` matches body `detections[i]`; `distance` is a cosine similarity, ≥ 0.90 = sure); `/sancho_perception/human_tracking` (anonymous `tid`); `camera_info` + head pan + TF; pose node + `regions_at`; person layer; `agent` rows with `kind='person'`; `/recognition/get_faceprint` only for id → name.
- **Build — ours:**
  - Robot: `people_relay` (rclpy only) turns `/face_recognitions` into a small JSON on `scene_graph/people` (name, id, similarity, tid, bbox, stamp). The raw messages carry a ~0.9 MB frame and must not cross Wi-Fi. `sancho_up.sh people` starts `perception_test`, `body_face_fusion_node` and the relay, only if they are not already running.
  - PC: `people` node.
    - Consent gate; sure sightings only (≥ 0.90, 2 hits in 2 s); bearing + range → room/place.
    - The range formula `Z = (8400/h)/10` from `face_cluster_node` assumes face boxes. With `body_face_fusion_node` the boxes are YOLOX bodies, so recalibrate k on bodies, or use bearing only with room-level answers.
    - Writes a live `agent` row and a `sighting` row.
  - Store: `sighting` table outside the edit history; retention purge; `forget(person)`.
  - Tools `last_seen(person)` and `occupancy(room)` (anonymous counts); a "seen recently" briefing line. Prompt: always give the age; "not seen" does not mean "not here".
  - Cloud: until the university's data-processing agreement for the API is confirmed, person tools return pseudonyms (P1, P2…) and the real name is put back locally before TTS. Questions about people can also go to the local model.
  - Viewer: person markers that fade, and the last seen time.
  - Step 0, without identities: body counts per room.
- **Privacy design:**

| Aspect | Rule |
|---|---|
| Who | Only person nodes with `consent=yes` (viewer or UC8); everyone else is an anonymous count. The recogniser still processes every face to decide that it is not enrolled; the DPIA covers this |
| Consent | Collected by someone outside the supervision line; saying no has no consequences |
| Stored | name, faceprint id, time, room and place, similarity, robot pose; no x,y |
| Never stored | images, face crops, embeddings; `faceprints_db.json` is never copied |
| Where | our SQLite DB on the PC; not in git |
| How long | 24 h by default; 7–14 days only inside a named study with its own consent |
| Who can ask | Lab members get room-level answers about consented people, and supervisors get exactly the same answers. No named per-room history and no per-person totals (hours present, arrival times). Personal history is told only to the person (UC8). Unknown speakers never get a location |
| Deletion | "olvida dónde me has visto", "olvídame", the viewer, Sancho's DELETE_USER (UC8) |
| Law (to confirm with the DPO) | Faces are biometric data (GDPR art. 9): explicit written consent, a DPIA (art. 35), the university's DPO informed, and a notice at the lab doors (art. 13). Workplace monitoring also falls under LOPDGDD art. 87–90. Write down that we rely on the AI Act research exemption (art. 2(6)). UC7 starts only with the DPO's written answer |

- **Depends on:** UC4; DPO, ethics and lab consent (requested in Phase 0)
- **Risks:** misidentification is socially costly; the robot only sees where it goes; CPU load on the robot next to Nav2; duplicated nodes if the lab's `identification.launch.py` already runs; monocular range.
- **Evaluate:**
  - Session: 6 consenting people for 2 h while the robot patrols. An observer logs who was where; no video is kept.
  - Metrics: sighting precision/recall (person + room); robot room vs projected position; answers scored correct/stale/wrong; frame-to-DB latency; relay vs raw bandwidth; robot CPU.
  - Baseline: `rumi/sessions/get_summary` (when, not where). Target: 0 wrong-person sightings.
  - Privacy–utility curve: score the "¿has visto a…?" and "¿hay alguien…?" questions at 4 levels: none, anonymous counts per room, named at room level, named at place level.
- **Demo:** Jorge walks past in 2.3.7 and a marker appears. Sancho moves to 2.3.6 and answers "hace un minuto, en la 2.3.7". A non-consented person walks by and nothing is stored.

### UC8 Consent, "¿qué sabes de mí?", "olvídame" — M
> Laura (new): enrollment (existing face flow) → "¿Puedo recordar dónde te veo? Puedes decir 'olvídame' cuando quieras." "Esta es mi mesa." — "Apuntado." Later: "¿Qué sabes de mí?" — "Tu nombre, tu mesa en la 2.3.6 y que te vi dos veces hoy." "Olvídame." — "Hecho." Pablo: "¿Qué sabes de Laura?" — "Eso solo se lo cuento a Laura."

- **Reuses:** face manager enrollment, `/logs/add` (`add_class`), `/recognition/training`, DELETE_USER; `things_of`; UC7 `sighting`.
- **Build — ours:**
  - Tools: `what_do_you_know(person)`, `forget_person(person, sightings|all)`, `claim_nearest(person, class)` ("esta es mi mesa" → nearest desk; confirm if two are close).
  - Self-only rule: the asker's id must equal the person's id, and only face identity counts.
  - On `add_class`, create the person node and ask for consent (default no).
  - Service `scene_graph/forget` (GetString `{"name"}`); viewer consent toggle and retention setting; a data note in our README.
  - Forget also purges the agent's transcripts, turn logs, `metrics/` and backups. The agent server runs with its own Claude config dir and `cleanupPeriodDays` ≤ the retention.
- **Build — fork:** DELETE_USER also calls `scene_graph/forget` (today it leaves sessions, memories and logs behind).
- **Depends on:** UC5 (face identity), UC7
- **Risks:**
  - Impersonation: answer personal questions only at high similarity, otherwise say nothing personal.
  - Personal data said aloud: offer the screen instead.
  - Sancho's `sessions.db` and `memory.db` are not cleaned, so Sancho says so.
  - Enrollment needs `hri_gui` on an X display.
- **Evaluate:** after forget, a grep for the name across the DB, transcripts, logs, metrics and backups returns nothing, and the agent says it knows nothing about the person; non-owner requests refused 20/20; a trust and perceived-control questionnaire before and after a week; opt-in rate.
- **Demo:** the story; the viewer's person list empties live.

### UC9 Ask when unsure — M
> "¿Dónde está la impresora?" — "Puede que haya una junto a la ventana de la 2.3.6, pero podría ser un archivador. ¿Sabes qué es?" — "Un archivador." — "Gracias, lo apunto." Idle, someone in front, the head turns: "Perdona, ¿eso es un armario o una mesa?"

- **Reuses:** `unsure()` (doubt below 60 %, alternatives above 15 %); `class_probs`; `entropy`; `class_set_by`, which `update_node` or rename sets on a label change and which `unsure()` and the viewer use to skip a node; the viewer's "Unsure objects" list; agent memory; `/head_goal`; `/sancho_perception/human_tracking`; `scannet_eval.py`.
- **Build — ours:**
  - `doubts(room, near, k)`, ranked by entropy × relevance (the robot's room, distance, often-asked classes).
  - Prompt: at most one clarification per conversation, and only when the answer depends on it.
  - `ask_help` node:
    - When idle with a person in front, it points the head and asks an A/B question.
    - It writes the label through `update_node`, or sets `class_set_by` explicitly when the human confirms the same class.
    - At most 1 question per person per day; "ahora no" mutes it.
  - Per-object ground-truth matching in `scannet_eval.py`.
  - Prompt variants (plain / numeric / verbal) for the hedging study.
- **Fork (proposal):** `ask_help` as a low-priority mission or an L4 hook, so the head does not fight the idle sweep and the face tracker.
- **Depends on:** UC1 and the edit tools; the Phase 0 labels.
- **Risks:**
  - Annoyance.
  - Wrong answers from people: accept them only from members, or when two agree.
  - "Eso" is ambiguous when only the head can point, so name the room and a sure landmark.
  - The operator may fix the lab graph faster by hand.
- **Evaluate:**
  - First, from the Phase 0 labels:
    - The operator baseline: minutes to fix every entry in "Unsure objects", and the final accuracy.
    - A reliability diagram and ECE for the vote share; use the 60 % threshold in spoken answers only if it is calibrated.
    - Duplicate, merged and missed objects per class (they break "¿cuántos…?").
    - UC9 and UC10 must beat the operator's cost. If the operator needs under ~1 h, evaluate them on uncorrected graphs (ScanNet, a new floor).
  - Offline (Phase 1, no robot): F1 and mAP vs question budget k = 0..50 per ScanNet scene. Compare none, random, lowest confidence, highest entropy, conformal and ours. The conformal baseline is calibrated so the class set holds the true class 90 % of the time, and asks when the set has more than one class.
  - Lab: 40 operator-labelled doubtful objects; accuracy gain per question; hedging study (§4).
- **Demo:** "Unsure objects" shows N; one answer later it shows N − 1 and the footer says "Ana: desk confirmed".

### UC10 Look and fix uncertain objects — M
> Operator: "Ve a comprobar el objeto dudoso de la 2.3.6." Sancho drives, points the head, takes one photo: "Parece una impresora, no un microondas. ¿Lo cambio?" — "Sí."

- **Reuses:** `goals.for_node` viewpoints, `go_to`; `/sancho_camera/image_rect`; `/head_goal`; `class_probs` as a closed answer set.
- **Build — ours:**
  - Robot-MCP tool `look(id)`: bearing from the DB pose → `/head_goal`, then one frame returned as real MCP image content (`type: image`, `mimeType`).
  - Image content in our MCP `serve()` (text only today).
  - Multiple choice over the candidate classes, plus "other / not visible".
  - `attrs.verified {by, time, previous}`; no image is kept.
  - Visiting order by gain / path length.
  - Baseline: the same check on the original mapping frames.
  - Jesús's `take_photo` returns a plain dict (with a `mime_type` key) that FastMCP most likely sends as base64 JSON text, not as an image. Test it in his mock mode before relying on it.
- **Depends on:** UC2, UC9
- **Risks:**
  - The frame goes to the cloud model and may show people: frames are taken on request only, never stored, and frames with people are skipped.
  - It is not yet verified that Claude Code passes MCP images to the model; test offline first.
  - The URDF has no optical frame for `nose_camera_link`.
  - The camera is only 640×480.
- **Evaluate:** 40 labelled doubtful objects, four methods: detector, VLM on mapping frames, embodied view, embodied view + human (UC9). Metrics: accuracy, abstentions, metres and seconds, human questions needed.
- **Demo:** the story; the label changes in the viewer with author `vlm`.

### UC11 Take me to a person — S
> Lab member: "Llévame a donde viste a Jorge." — "Le vi hace cinco minutos en la 2.3.7. Vamos." Visitor: "Vengo a ver a Jorge." — "Te llevo a su despacho."

- **Reuses:** UC7 `last_seen`; `belongs_to` (desk, office); UC2 `go_to` and motion rules.
- **Build — ours:**
  - `goals.for_node(person)` uses the place of the last sure sighting, else the person's desk or office (today it answers "has no place in the map").
  - Unknown speakers never get a location, only the fixed office from the graph.
  - Search step (head sweep), hour-of-day history and simulated searches: later, and only if needed, because they need long retention.
- **Depends on:** UC2, UC7
- **Risks:** it can feel like surveillance (consented people only, a "no me busques" flag, never a follow mode). The drive outlasts `sancho_ask`'s 35 s timeout, so the navigation node announces arrival, not the agent.
- **Evaluate:** 10 trials with the target at the last place, moved, or absent. Metrics: success, time, false "aquí está".
- **Demo:** the story, then again with Jorge gone.

### UC14 Live graph: missing and moved objects — M (L with new objects)
> Someone moves the plant to the 2.3.7. Sancho drives past. Viewer: "plant: not seen at its place (3 views)". "¿Dónde está la planta?" — "Estaba en la 2.3.6; hoy no la he visto allí." The operator fixes it with one click.

- **Reuses:** `/sancho_camera/image_rect`; Astra `/astra_camera/color/image_raw` and `/astra_camera/depth/image_raw` (+ `camera_info`); TF; a localisation gate on the `/amcl_pose` covariance, as Sancho's Nav2 IsLocalized does (max 0.05); our mapping detectors (SAM 3, YOLOE-26); live DB reload; normal drives via `go_to` or the roaming mission.
- **Build — ours:**
  - `observation` table (seen / expected-not-seen), separate from `change`.
  - `observe` node on the PC GPU:
    - ~1 Hz keyframes, only while localised and moving slowly.
    - Detector limited to 5–10 movable graph classes.
    - Association by class + 3D distance.
  - "Missing?" / "moved?" flags after n expected-not-seen views (inside the camera frustum, not occluded).
  - Viewer "changes since…" with accept/reject; author-scoped undo (UC6).
  - Later (L): new objects stay "proposed" until n views or a human confirms them; live detections merge into `class_probs` unless a human set the class.
- **Depends on:** UC2, UC4, UC6
- **Risks:** Wi-Fi bandwidth; localisation error and map offset → false "moved" (frame check, UC2); people in frames (never stored); unattended patrols need permission. "Built once" still holds: perception only flags, the operator decides.
- **Evaluate:**
  - Staged changes: move 8, remove 4, leave 8 unchanged; add 4 once proposals exist.
  - Metrics: precision/recall per type, position error, false alarms in a no-change run.
  - Baselines: static graph, full offline rebuild, last-observation-wins.
- **Demo:** move a chair; after one pass the viewer marks it amber; then "¿Qué ha cambiado en la 2.3.6?".

### Later: UC12 messages and errands, UC13 guided tour
- **UC12** "Cuando veas a Ana, dile que su paquete ha llegado": a `message` side layer, delivered on a sure sighting and in private ("tienes un mensaje de Pablo, di 'léelo'"); errands run as BT missions. Needs UC2 (BT mode), UC5 and UC7. Risky (spoken messages, wrong recipient), so only if the field week asks for it.
- **UC13** "Enséñanos el laboratorio": no new node, only a demo script that chains `go_to`, `context` and operator text from `attrs.tour_text`, in the current language (UC3). Only consented names are said.

## 3. Roadmap

| Phase | When | Content | Demo at the end |
|---|---|---|---|
| 0 | weeks 1–2 | Send the requests now, because they take months: DPO and ethics committee, lab consent policy, ask mode + overlay (Q2), robot time (Q11), stop polygon. In the viewer, rename lingbot's rooms to 2.3.6/2.3.7 and add people and owners (or demo on `lab_sam3`). Label the true class of all 286 objects (operator baseline, calibration data). Write the ground-truth exam and the ungrounded-mention check | Labels, calibration plot, exam baseline |
| 1 | next 8–10 weeks | UC1; UC2 in voice mode, supervised (battery guard, motion rules, operator at the E-stop until the stop polygon exists); UC3 switch phrase; UC4 robot card; UC5 with spoken identity; UC6 with confirmed edits and the restricted tool set. In parallel: UC9 offline (ScanNet, budget k, conformal) | One session: ask, correct, "mi mesa", switch language, "llévame allí", "Sancho, para", all live in the viewer |
| 2 | following 3–4 months | UC7 + UC8 (only after written DPO and ethics approval), UC5 face identity, UC9 on the robot, UC2 in BT mode. The order follows the chosen paper's experiments and deadline | "¿Has visto a Jorge?" with consent and forget; Sancho asks about an unsure object; a trip through the BT |
| 3 | after | UC10, UC11, UC14; later UC12, UC13 and UC14's new-object proposals | Look and fix, take me to a person, a missing object flagged on a drive |

**Exit criteria.**
- Phase 1:
  - ≥ 85 % on the ground-truth exam in Spanish.
  - Hotword-to-audio p90 < 6 s.
  - 20 supervised trips with 0 safety interventions.
  - 0 `go_to` calls on non-motion questions.
  - A stop polygon in place; otherwise trips keep an operator at the E-stop.
  - The paper is chosen (Q9).
- Phase 2: UC7 starts only with written DPO and ethics approval. Exit: 0 wrong-person sightings, and after forget the grep finds nothing.

UC7 never ships without UC8.

Shared enablers (build once):

| Enabler | Where | Needed by |
|---|---|---|
| Overlay for fork packages on the robot | robot, our session only | UC1, UC5, UC8 |
| Lock + mode check in `sancho.sh` (ask vs voice) | ours | all spoken cases |
| `set_agent_attrs` (live, not in history) | ours, store | UC4, UC7 |
| `sighting` / `observation` tables outside `change` | ours, store | UC7, UC14 |
| Author-scoped undo, restricted voice tool set | ours, store | UC6, UC14 |
| Motion rules + battery guard for `go_to` | ours | UC2, UC10, UC11 |
| `goal_pose(id)` + topology export `sg_<slug>` | ours | UC2 (BT mode), UC12 |
| Image content in our MCP | ours | UC10 |

```mermaid
graph LR
  UC1[UC1 Ask] --> UC5[UC5 Who asks]
  UC1 --> UC6[UC6 Reports]
  UC5 -. authors .-> UC6
  UC1 --> UC9[UC9 Ask when unsure]
  UC1 -. BT mode .-> UC2[UC2 Take me there]
  UC4[UC4 Live window] --> UC7[UC7 People history] --> UC8[UC8 Consent]
  UC5 --> UC8
  UC2 --> UC10[UC10 Look and fix]
  UC9 --> UC10
  UC2 --> UC11[UC11 Take me to a person]
  UC7 --> UC11
  UC2 --> UC14[UC14 Live graph]
  UC4 --> UC14
  UC6 --> UC14
```

## 4. Evaluation plan

**Exam (offline, after every change).**
- Extend `scene_graph exam` with:
  - Spanish and mixed-language questions.
  - Possessives with a given speaker.
  - Corrections in Spanish.
  - Navigation targets (which node `go_to` received, run against `sim_mock_env`).
  - People and time, from a synthetic sightings fixture.
  - Robot state (battery, goal).
- New checks:
  - 10 questions that are not motion requests → 0 `go_to` calls.
  - 10 questions about objects that do not exist ("¿dónde está el proyector?") → "no lo tengo en el mapa".
  - 10 two-speaker sequences → 0 leaks.
  - Ungrounded-mention rate: every object or room named in an answer must match a node id that a tool returned in that turn (checked from the logs).
- Reference today: 18/18 at 2.7 s on `lab_sam3`, English exam. The lingbot graph and Spanish are not yet scored.

**Ground-truth exam.** The generated exam only shows that the agent agrees with the graph, not that the answers are true in the building. 3 lab members who have not seen the graph write 60 questions, and an observer checks the answers in the building. Report end-to-end accuracy, and split errors into graph errors and agent errors by re-asking with an operator-corrected graph. Give Wilson 95 % confidence intervals for every rate, robot trials included.

**Interface benchmark.** The same exam run as a matrix:
- Interface: whole graph in the prompt, tools only, briefing + tools (ours).
- Model: Sonnet, local qwen3.5:9b.
- Graph: `lab_sam3`, `lab_sam3_lingbot`, ScanNet scenes.
- Language: en, es.
- 3 repeats. Metrics: accuracy per category, edits checked in the DB, latency p50/p95, tool calls, cost.

**Logging (one record per turn).** Ask mode: `conversation_log/add`. Voice mode: `scene_graph_robot/voice`, extended with the language, the speaker and the node ids the tools touched. Also the `change` table (author), `sighting`, `observation` and navigation events. Driver and analysis scripts live in `scene_graph/scripts/evaluation/`, results in `scene_graph/metrics/`. No audio or video is kept, and logs follow the retention and forget rules (UC8).

**Robot trials (scripted, ground truth by an observer).**

| Trial | Cases | Primary metric |
|---|---|---|
| 20 guided trips, 10 targets | UC2, UC11 | success ≤ 1 m (facing the target in voice mode); interventions |
| 20 voice stops, motors running | UC2 | end of "para" to zero `cmd_vel`, p95; misses |
| Frame check, 10 surveyed points | UC2, UC7, UC14 | graph→map residual < 0.2 m |
| 2 h people session, 6 volunteers | UC7 | sighting precision/recall (person + room); wrong person = 0 |
| 40 labelled doubtful objects | UC9, UC10 | class accuracy gain per human question / per metre driven |
| Staged changes (8 moved / 4 removed / 8 unchanged) | UC14 | change precision/recall per type; false alarms |

**HRI studies.**
- *Hedging (UC9):*
  - Participants who do not know the lab (other departments or buildings); lab members could check the answers from memory.
  - First a screen-based study on ScanNet scenes and photos of the lab, then on the robot.
  - Within-subject, N ≈ 15–20: three phrasings (plain, numbers, "creo que…, podría ser…") × 12 questions, half of them where the detector is wrong.
  - Measures: appropriate reliance (trust when right, check when wrong), Brier score of the stated confidence, decision time, trust items.
  - Mixed-effects models (participant, question); hypotheses pre-registered on OSF.
  - The winning phrasing sets the agent prompt for every case.
- *Field week (UC1, UC6, UC7):* lab members use Sancho for a week. Measures: questions answered correctly ("¿te ha servido?"), user-reported errors per 100 questions, corrections, opt-in/opt-out rates, annoyance and usefulness ratings.
- *Ethics:* information sheet, opt-in consent, data deleted at the end of each study; approval requested in Phase 0.

**Papers.** One primary paper, chosen by the end of Phase 1.
- **P1 (proposed primary).**
  - Claim: carrying each object's class uncertainty from the 3D scene graph into hedged answers and targeted questions improves appropriate reliance over top-1 answers, with at most k questions per room.
  - Setup: lab + ScanNet; UC9, UC10 and the hedging study.
  - Related work: KnowNo (Ren et al. 2023, conformal prediction for asking for help), ConceptGraphs, HOV-SG.
  - Target: RO-MAN or IROS 2027 (deadlines usually around March, to check), or RA-L.
- **P2 (second).** A people-aware temporal scene graph with privacy built in, with the privacy–utility curve (UC5, UC7, UC8). Related: Hydra/Khronos, Clio.
- **Later:** P3, a lifelong graph with a human-correction channel (UC6, UC14); P4, a benchmark of agents using the building MCP + robot MCP (related: SayPlan).

## 5. Coordination with the lab

**Shared resources.**

| Resource | Used by | Rule |
|---|---|---|
| Robot session | everyone | `sancho.sh` (today: `check`, `start`, `stop`, `dock`, `ask`, `log`, `rviz`) gets a lock (owner, mode, expiry) and a `status` command. `stop` and every start remove stale `sg_*` nodes, restart the lab's default launch and check the robot is docked. Robot time is booked in the lab calendar |
| Mic + wake word | BT L2 conversation, our voice node, Jesús's Gemini Live client (opens the device directly, no wake word) | One listener per session; `sancho.sh` checks before starting |
| `sancho_hri/speech/tts` | `dialog_core` TTS, our Piper | Never both; voice mode runs without `dialog_core` |
| `/play_tts` (speaker) | BT, Jesús's `speak`, our nodes | Our announcements wait until no turn is active; `speak` stays out of our agent's allowlist |
| Nav2 `navigate_to_pose` | BT (missions, roaming, docking), Jesús's `navigate_to_pose`, our `go_to` | `go_to` only in voice mode or behind the guard; with the BT up, go through `mission_action`; `stop` never cancels docking |
| Nav2 collision monitor | everyone | Only slows the robot today; ask the navigation owners for a ~0.3 m `stop` polygon in our overlay launch |
| Head `/head_goal` | BT idle sweep, face tracker, attention | Our head pointing only in voice mode, or inside a mission |
| `/topology_graph/graph` | `ResolveTargetNode`, roaming, `InjectWaypoints`, Jesús's agents | Our nodes are `sg_*`, type `sg`, live only, removed on exit, never saved |
| Face pipeline | lab vision code; models only on the robot | Check `ros2 node list` first; never start duplicates |
| Robot install | everyone | Fork packages go into our overlay, never into the lab's `ros2_ws` |

**Jesús's MCP (his robot MCP next to our building MCP).**
- *Our agent → his MCP:* already wired with `SANCHO_MCP_URL`, never tried on the robot.
  - Allow only `take_photo` (probably arrives as JSON text, not an image; see UC10), `rotate_in_place` and `get_current_mission` (the mission tools exist only on `mission_mcp`/`sancho_acp`).
  - Leave out:
    - `mission_move_and_talk`: it blocks until the mission ends, past our 35 s / 90 s timeouts, and its `move_and_talk` type exists only in his mission BT.
    - `speak`: double speech.
    - `navigate_to_pose`: we use `go_to`.
    - `mission_random_move`: it never returns.
    - `clear_all_missions_from_blackboard`.
- *His agents → our graph:* propose an `ask_building(question)` tool on his server that calls `scene_graph/ask_text` (~15 lines, on his branch). Later: HTTP transport for our MCP, or ACP honouring per-session `mcp_servers`.
- *Shared place names:* `move_and_talk` resolves our `sg_*` labels. `get_topological_map` hides them, because it keeps only `space` and `docking` nodes, unless he adds `sg` to `allowed_types`.
- *Notes to share with him (found while reading his branches; to confirm with him):*
  - `get_topological_map` returns the yaw as `position.z`.
  - `pop_mission_from_blackboard` cancels the active mission, not the next one.
  - `move_and_talk` says it accepts `x,y` but only matches labels.
  - ACP "observe" mode does not gate missions.
  - `take_photo` returns a plain dict, not MCP image content.

**What to ask whom.**

| Who | Question |
|---|---|
| Jesús | Plan to deploy his MCP and mission BT on the robot; the `ask_building` tool; `sg` in `allowed_types`; sharing the mic with the Live client |
| `sancho_behavior` owners | Which mission interface is on the robot and which will reach `main`; `x,y,yaw` targets in `ResolveTargetNode` or a `go_to_pose` mission; an L4 hook for UC9 |
| `sancho_navigation` owners | A `stop` polygon in the collision monitor for our sessions |
| `sancho_vision` owners | Running identification on the robot in our sessions; a consent question at enrollment; DELETE_USER calling `scene_graph/forget` |
| `sancho_hri` owners | Merging ASK_MAP; passing `user_name`; a list-friendly template; a language parameter (only if wanted) |
| Lab lead, DPO | Consent and retention policy; DPIA; robot time; unattended runs |

**Fork vs our repo.**

| Fork (branches from `scene_graph_ask`) | Our repo (`scene_graph`) |
|---|---|
| Done: ASK_MAP. To do: `user_name` into ASK_MAP; a list-friendly template; DELETE_USER → `scene_graph/forget`. Proposals: `x,y,yaw` targets, an `ask_help` hook, English dialog | Everything else: store tables, tools, prompts, nodes (`people_relay`, `people`, `observe`, topology export), viewer, exams, evaluation scripts, `sancho.sh`, `sancho_up.sh` |
| Small changes, reviewed with the owners, no ROS interface removed, proposed before any merge to `main` | No Sancho code copied; no faces, images or embeddings anywhere |

## 6. Open questions for supervisors

1. UC7 consent: we send the DPO and ethics requests in week 1. Who collects consent (someone outside the supervision line)? Is 24 h the right default retention? Who may ask about whom?
2. Ask mode means launching the robot's BT with our `sancho_hri` overlay in our sessions, which reverses the rule in `scripts/robot/README.md`. Is that allowed? Should ASK_MAP go to `main`?
3. Which mission BT will the robot run: the robot copy with `speak_and_interact`, or Jesús's `move_and_talk` + `/bt/*`? Our navigation will target that one.
4. Should our scene graph become the source of place names for `topology_graph`, so that all agents share them?
5. Cloud data: Claude sees questions, tool results and (UC10) camera frames, and Sancho's generator uses a cloud LLM. Is there a data-processing agreement for the API? Until there is, we use pseudonyms for people or the local fallback (qwen3.5:9b, 14/18).
6. Should Sancho's own dialog become bilingual, or is English in our voice mode enough?
7. Are unattended runs (UC14 drives, UC9 idle questions) allowed, and when?
8. May perception flag graph changes for the operator to confirm (UC14), or must the graph stay strictly built once?
9. Which paper comes first (decided by the end of Phase 1)? We propose P1.
10. Do the HRI studies need formal ethics approval, and may lab members take part? (The hedging study uses outsiders only.)
11. Robot time: how many supervised sessions per week, and is a GPU on the robot an option?

## Appendix A. Building blocks

### Sancho (this repo)

| Block | Interfaces | State |
|---|---|---|
| Wake word, mic sessions | `/voice_events/hotword_detected` (Empty), `/sancho_audio/microphone/mono` (ChunkMono), `/sancho_audio/set_audio_session` (SetAudioSession) | main + robot |
| Listen, STT | action `/listen_voice` (ListenVoice), `sancho_hri/speech/stt` (STT) | Whisper fixed to `es` |
| Speech out | action `/play_tts` (PlayTTS) → `sancho_hri/speech/tts` (TTS) | `audio_player` sends only `text`; PlayTTS `model`/`speaker` are dropped |
| Dialog | `sancho_hri/ai/prompt` (SanchoPrompt: `chat_id`, `text`, `args_json` `{user_id,user_name}`, `mode`), `conversation_log/add` (ConversationTurn); orders DELETE_USER, RENAME_USER, TAKE_PICTURE, **ASK_MAP** | Spanish only; ASK_MAP only on `scene_graph_ask`; `ask_map()` gets the question, not the speaker; `Unknown` when there is no speaker, and stored as if it were a real id |
| Active speaker | `/active_speaker_info` (String JSON `{id,name}`) | main + robot |
| Person tracking | `/sancho_perception/human_tracking` (FaceDetectionArray, `tid`) | YOLOX person-only; full frame in every message |
| Face recognition | `/face_recognitions` (FaceRecognitionArray; `distance` is a cosine similarity, ≥ 0.90 = sure), `/recognition/training`, `/recognition/get_faceprint` | models only on the robot |
| Face manager | `/logic/info/actual_people` (ids + seconds), `/rumi/sessions/process` (SessionMessage), `/logs/add` (Log) | needs `hri_gui` on an X display |
| Sighting history | `rumi/sessions/get_summary` (GetString) | who and when, not where; not launched |
| Behavior tree | L1 battery > L2 hotword > L3 missions > L4 idle | `main`: missions on the topic `/mission_request`. Action `mission_action` (Mission) on the robot copy (`social_approach`, `speak_and_interact`, `roaming`) and on `sancho_acp`/`mission_mcp` (`move_and_talk`, `roaming` + `/bt/get_mission`, `/bt/pop_mission`, `/bt/clear_missions`) |
| Nav2 | `navigate_to_pose`, `compute_path_to_pose`, `/amcl_pose` | map `module2.3`; IsLocalized max covariance 0.05 (`sancho_navigation/bt/main.xml`); collision monitor only slows |
| Topology map | `/topology_graph/graph` (Graph: `AddNode`, `GetAllNodes`, …) | 7 spaces, 2 passages (CP/SP/ING nodes for `InjectWaypoints`), dock; internal labels (`room_2.3.6`); `ResolveTargetNode` sets yaw 0 |
| Head, face, battery | `/head_goal` (PoseStamped), `/head_controller/rotate` (RotateHead), `/face/mode` (String), `/battery_state` (BatteryState, percentage 0–100) | main + robot |
| Cameras | `/sancho_camera/image_rect`, `/sancho_camera/camera_info`, `/wxxms/joint_states`; Astra `/astra_camera/{color,depth}/image_raw` + `camera_info` | 640×480 monocular on pan/tilt; Astra RGB-D on the base |
| Jesús's robot MCP | HTTP `:8000/mcp`. `sancho_mcp`: `get_topological_map`, `navigate_to_pose`, `rotate_in_place`, `take_photo`, `get_current_pose`, `speak`. The mission tools (`get_current_mission`, pop/clear, `mission_random_move`, `mission_move_and_talk`) exist only on `mission_mcp`/`sancho_acp` | not on the robot |

### scene_graph (ours, branch `graph-core`)

| Block | Interfaces | State |
|---|---|---|
| Graph DB | SQLite: maps, graphs, layers (object, place, room, workspace; `person` side layer), `change` (history, undo), `agent` (live poses) | default `lab_sam3_lingbot`: 286 objects, 29 places, rooms `office`/`office_workspace`, no people; `lab_sam3`: rooms 2.3.6/2.3.7, 4 people, 2 `belongs_to` |
| Agent tools | 20 tools (`find_nodes`, `get_node`, `things_of`, `spatial`, `context`, edits, layers, `history`, `undo`); `unsure_class` when the class has < 60 % of the votes; `briefing` (robot room, rooms, people, counts) | about a third of the objects unsure (103 of 286) |
| Agent | Claude Code + graph MCP, always on: `POST /ask {question, language}` on `:8785` | 18/18 at 2.7 s on `lab_sam3`, English exam; lingbot graph and Spanish not scored |
| Pose | `/amcl_pose` → `agent` table; room changes only logged | runs; briefing ignores covariance |
| Navigation | `scene_graph/go_to` (GoTo, node id), `scene_graph/stop` (Trigger), `scene_graph/navigation` (String); MCP `go_to`, `stop` | goal ring 0.7 m outside the box, checked with the planner; no real drive on Sancho recorded |
| Voice | Sancho's hotword, mic session and `/play_tts`; Whisper (~0.5 s GPU, ~1 s CPU); Piper en/es serving `sancho_hri/speech/tts`; publishes `scene_graph_robot/voice` | language fixed at start; STOP checked after wake word + STT |
| `sancho_ask` | `scene_graph/ask_text` (GetString `{"question"}`) for ASK_MAP | `es` hard-coded, 35 s timeout |
| ROS graph server | `scene_graph/run_tool`, `scene_graph/updates`, markers | not started by `robot.launch.py` |
| Viewer | `127.0.0.1:8780` (port-forward), live via SSE, edits with author, "Unsure objects" list | runs; the `scene_graph_ros` viewer uses `8781` |
| Exam | questions and checks generated from any graph | English only |
| Frame alignment | graph (Voxeland map) vs Nav2 `module2.3` | offset not measured |