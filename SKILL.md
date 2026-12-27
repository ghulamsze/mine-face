---
name: mineface
description: Skill for developing and maintaining the MineFace Python desktop face-recognition application, including RTSP camera streaming, InsightFace face detection and embeddings, player database, recognition, tracking, Minecraft-style nametags, and future PySide6 GUI integration.
---

# MineFace — Project Context & Coding Skill

## 1. Project Identity

**MineFace** is a Python desktop application for Minecraft-themed face recognition and student identification.

Core concept:

`Camera → Face Detection → Face Embedding → Database Matching → Verification → Minecraft Nametag`

The final system should:
- register students using `nama` and `NIM`
- store multiple face embeddings per person
- recognize one or multiple people from a live camera
- show a Minecraft-style nametag above each recognized face
- show `? UNKNOWN PLAYER` for unknown faces
- use a local player database
- use a Minecraft-themed PySide6 desktop GUI

The project is not just a webcam demo. It is intended to become a complete desktop application.

---

## 2. Current Status

Important current state:
- PyDracula has been deleted from the project.
- The current working base is the standalone MineFace/OpenCV application.
- PySide6 is installed but is not currently integrated into the beta.
- Do not reintroduce PyDracula unless the user explicitly requests it.

The **camera + face-detection beta has already been tested successfully**.

Verified concepts:
- iPhone camera can provide an RTSP stream.
- OpenCV can receive the RTSP stream.
- InsightFace can detect faces from the stream.
- Portrait video can be displayed without stretching.
- A Minecraft-themed background can be used.
- Minecraft-style nametags can be drawn.
- Nametag position can be smoothed.
- Font rendering can use a custom TTF through Pillow.
- The program can close when the OpenCV window is closed.
- RTSP failure/disconnection handling exists in the beta.

Current next phase:

> **Modularize the verified beta first, then build database, embedding, matching, registration, verification, and PySide6 GUI around it.**

Do not rewrite the working beta from scratch unless explicitly requested.

---

## 3. Technology Stack

Current environment:

- Python `3.14.7`
- PySide6 `6.11.2`
- InsightFace `2.0`
- ONNX Runtime `1.30.0`
- OpenCV `5.0.0.93`
- NumPy `2.5.3`
- Pillow for custom font rendering when needed

Face model:
- InsightFace `buffalo_l`

Current inference:
- CPU

GUI foundation:
- Modern GUI PyDracula / PySide6

PyDracula is only the GUI foundation. InsightFace remains a Python dependency.

---

## 4. Target Architecture

```text
MineFace/
├── main.py
├── config.py
├── requirements.txt
├── README.md
│
├── app/
│   ├── __init__.py
│   └── controller.py
│
├── camera/
│   ├── __init__.py
│   └── camera_manager.py
│
├── recognition/
│   ├── __init__.py
│   ├── face_detector.py
│   ├── face_encoder.py
│   ├── face_matcher.py
│   └── verifier.py
│
├── database/
│   ├── __init__.py
│   ├── player_database.py
│   ├── players.json
│   └── embeddings/
│
├── registration/
│   ├── __init__.py
│   └── registration_manager.py
│
├── tracking/
│   ├── __init__.py
│   └── smooth_tracker.py
│
├── ui/
│   ├── __init__.py
│   ├── main_window.py
│   ├── screens/
│   │   ├── start_screen.py
│   │   ├── menu_screen.py
│   │   ├── register_screen.py
│   │   ├── scan_screen.py
│   │   ├── recognition_screen.py
│   │   └── database_screen.py
│   └── components/
│       ├── nametag.py
│       ├── hud.py
│       ├── player_card.py
│       └── minecraft_button.py
│
├── utils/
│   ├── __init__.py
│   ├── font_manager.py
│   ├── background_manager.py
│   ├── display.py
│   ├── validators.py
│   ├── image_utils.py
│   └── logger.py
│
└── assets/
    ├── fonts/
    ├── icons/
    ├── textures/
    └── sounds/
```

This structure may evolve, but responsibilities should stay separated.

---

## 5. Core Architecture

```text
ApplicationController
├── CameraManager
├── FaceDetector
├── FaceEncoder
├── FaceMatcher
├── VerificationManager
├── PlayerDatabase
├── RegistrationManager
└── UI
    ├── StartScreen
    ├── MenuScreen
    ├── RegisterScreen
    ├── ScanScreen
    ├── RecognitionScreen
    └── DatabaseScreen
```

Responsibilities:

### CameraManager
Only camera/RTSP:
- start
- read frame
- stop
- availability
- disconnect handling

Do not put recognition logic here.

### FaceDetector
- detect faces
- return bounding boxes
- optionally return detection confidence

### FaceEncoder
- generate face embeddings
- use InsightFace/ArcFace
- remain independent from UI

### FaceMatcher
- compare query embeddings with stored embeddings
- calculate vector similarity
- apply recognition threshold
- return candidate identity

### VerificationManager
- stabilize identity across frames
- avoid accepting identity from a single accidental frame

### PlayerDatabase
- store/load `players.json`
- store/load `.npy` embeddings
- search players
- duplicate NIM checking
- duplicate face checking

### RegistrationManager
- registration workflow
- sample collection
- quality checks
- embedding creation
- duplicate checks
- saving player

### UI
- screens
- buttons
- visual states
- Minecraft theme
- recognition display

Do not mix all of these responsibilities into one file.

---

## 6. Player Data Model

Current intended metadata:

```json
[
  {
    "player_id": "MHS001",
    "nama": "Ahmad Fauzan",
    "nim": "230123001",
    "embedding_file": "embeddings/MHS001.npy"
  }
]
```

Meaning:
- `player_id`: internal unique ID
- `nama`: student name
- `nim`: student number
- `embedding_file`: path to stored NumPy embeddings

A person can have multiple embeddings.

Concept:

```text
players.json
    ↓
player metadata

embeddings/MHS001.npy
    ↓
embedding_1
embedding_2
...
embedding_n
```

---

## 7. Registration Flow

```text
START
 ↓
START SCREEN
 ↓
MAIN MENU
 ↓
REGISTER PLAYER
 ↓
INPUT NAME
 ↓
INPUT NIM
 ↓
VALIDATE
 ↓
START FACE SCAN
 ↓
OPEN CAMERA
 ↓
FACE DETECTION
 ↓
QUALITY CHECK
 ↓
CAPTURE SAMPLE
 ↓
GENERATE EMBEDDING
 ↓
COLLECT ~10 VARIED SAMPLES
 ↓
DUPLICATE CHECK
 ↓
SAVE PLAYER
 ↓
PLAYER CREATED
 ↓
BACK TO MENU
```

Do NOT collect ten identical consecutive frames.

Samples should vary naturally:
- slight left/right movement
- looking forward
- slight up/down
- natural expression
- reasonable distance changes

Reject or avoid:
- severe blur
- face partially outside frame
- multiple faces during registration
- very dark frames
- extremely small face

---

## 8. Recognition Flow

```text
START
 ↓
MAIN MENU
 ↓
RECOGNIZE PLAYER
 ↓
OPEN CAMERA
 ↓
FACE DETECTION
 ↓
FACE EMBEDDING
 ↓
COMPARE DATABASE
 ↓
THRESHOLD CHECK
 ├── UNKNOWN → Unknown Tag
 └── MATCH
       ↓
 TEMPORAL VERIFICATION
       ↓
 PLAYER VERIFIED
       ↓
 MINECRAFT NAMETAG
       ↓
 HUD
```

Multiple faces must be supported.

Each face has its own:
- bounding box
- embedding
- match result
- similarity
- verification state
- nametag

---

## 9. Unknown Player

If similarity is below the configured recognition threshold:

```text
? UNKNOWN PLAYER
```

Never force the closest database identity onto an unknown person.

---

## 10. Minecraft Nametag

Desired style:

```text
┌───────────────────────────────┐
│ Muh Ghulam Al Firdaus         │
│ Ramadhan                      │
│ 60900125061                   │
└───────────────────────────────┘
```

Current desired text:

```text
Muh Ghulam Al Firdaus Ramadhan
60900125061
```

Requirements:
- no `NIM:` prefix
- white pixel/Minecraft-like font
- dark shadow offset
- black/dark semi-transparent background
- around 25% black opacity
- Minecraft server-style appearance
- no unnecessary border
- dynamic width
- dynamic scaling based on apparent face size
- readable text
- sensible wrapping

The user supplied a visual reference showing white pixel-style text with a dark shadow.

---

## 11. Font Rendering

A `.ttf` exists/will exist in:

```text
assets/fonts/
```

For OpenCV rendering, use Pillow:

```text
Pillow ImageFont.truetype()
        ↓
render text on small ROI
        ↓
composite onto OpenCV frame
```

Reason:

`cv2.putText()` cannot directly load arbitrary TTF/OTF fonts.

Do not silently download copyrighted Minecraft fonts.

If the user supplies a font, use that file.

---

## 12. Camera

Current hardware path:

```text
iPhone
  ↓
OctoStream
  ↓
RTSP
  ↓
OpenCV
```

Current test RTSP URL:

```text
rtsp://192.168.18.223:554/stream
```

This is a local address and can change.

Put the URL in `config.py`, not in multiple modules.

Example:

```python
RTSP_URL = "rtsp://192.168.18.223:554/stream"
```

Camera requirements:
- do not open camera at application startup
- open only on registration/recognition screens
- release camera when leaving camera screens
- handle RTSP failure
- do not recreate `VideoCapture` every frame

The user previously requested that if OctoStream is stopped/disconnected, the program should close immediately.

---

## 13. Performance Constraints

Full `buffalo_l` analysis on CPU was too slow.

Beta mitigation:
- detection-only InsightFace mode
- `det_size=(320, 320)`
- detect every several frames
- asynchronous camera reading
- smoothing/tracking
- cached fonts
- render only the small nametag ROI

Detection-only configuration used:

```python
app = FaceAnalysis(
    name="buffalo_l",
    allowed_modules=["detection"],
    providers=["CPUExecutionProvider"]
)

app.prepare(
    ctx_id=-1,
    det_size=(320, 320)
)
```

Do not increase inference cost without a clear reason.

Avoid:
- reloading the model
- reopening camera every frame
- loading fonts every frame
- processing the entire frame for small UI text

---

## 14. Tracking vs Verification

These are different.

### Tracking / smoothing

Purpose:
```text
Raw face box
 ↓
Smooth tracker
 ↓
Stable position
 ↓
Nametag
```

The beta used values around:

```python
SMOOTHING_FACTOR = 0.22
MAX_MISSING_FRAMES = 18
```

These values may be tuned.

### Identity verification

Purpose:

```text
Frame 1 → Ahmad
Frame 2 → Ahmad
Frame 3 → Ahmad
...
→ stable identity
```

Do not confuse positional smoothing with identity verification.

---

## 15. Portrait Display

The iPhone stream is portrait-oriented.

Requirements:
- preserve aspect ratio
- never stretch
- keep portrait video centered
- do not make video fill the entire enlarged window
- background can occupy surrounding space
- intended base size is around `400 × 711`

Background:

```text
assets/background.png
```

Background should be scaled/cropped to cover the display area.

---

## 16. Window Behavior

Beta behavior:
- `Q` closes
- `ESC` closes
- closing the OpenCV window closes the program
- RTSP failure eventually terminates the application
- `cv2.getWindowProperty()` checks whether the window is still visible

When modularizing, preserve this behavior.

---

## 17. Beta Components

The verified beta contained concepts/classes similar to:

```text
CameraReader
AsyncFaceDetector
SmoothTracker
FontManager
BackgroundManager
MinecraftNametag
```

The exact implementation should come from the user's actual beta source when available.

If the source file is available, inspect it before replacing it.

Do not invent a replacement implementation when the source can be inspected.

---

## 18. Modularization Strategy

Use the beta as the behavioral reference.

Recommended sequence:

```text
WORKING BETA
 ↓
extract CameraManager
 ↓ test
extract FaceDetector
 ↓ test
extract Tracker
 ↓ test
extract FontManager
 ↓ test
extract BackgroundManager
 ↓ test
extract Nametag
 ↓ test
create controller/main
 ↓ test
```

Rules:
1. Preserve behavior first.
2. Move code into modules.
3. Test after each meaningful extraction.
4. Optimize only after behavior remains stable.
5. Do not introduce database/UI changes while validating basic modularization.
6. Do not replace the working RTSP implementation without a reason.

---

## 19. Database Phase

After modularization, implement:

```text
database/
├── players.json
└── embeddings/
```

Required operations:
- create player
- load players
- save players
- find by NIM
- find by player ID
- load embeddings
- save embeddings
- duplicate NIM check
- duplicate face check

---

## 20. Face Embedding Strategy

Do not train a new neural network from scratch.

Architecture:

```text
InsightFace / ArcFace pretrained model
        ↓
face embedding
        ↓
stored embedding
        ↓
future query embedding
        ↓
vector similarity
```

Academic description:

> The system uses a pretrained face-recognition model to generate facial embeddings. These embeddings are stored and later compared using vector similarity for identity matching.

---

## 21. Matching

Concept:

```text
query embedding
      ↓
compare with stored embeddings
      ↓
similarity score
      ↓
threshold
      ↓
MATCH / UNKNOWN
```

Cosine similarity is a suitable approach.

Important:
- similarity is not automatically a probability
- a UI value such as `96%` should not be described as a literal statistical probability
- the threshold should be calibrated experimentally using the actual dataset

---

## 22. Duplicate Registration

Before saving:

### Duplicate NIM

```text
new NIM == existing NIM
```

If yes:
- reject registration

### Duplicate face

Compare new embeddings against registered embeddings.

If similarity is too high:
- warn that the face may already be registered

Thresholds should be configurable.

---

## 23. PySide6 GUI

Target flow:

```text
START SCREEN
 ↓
MAIN MENU
 ├── REGISTER PLAYER
 ├── RECOGNIZE PLAYER
 ├── PLAYER DATABASE
 └── EXIT
```

### Start Screen

```text
MINEFACE
Face Recognition Player System
```

### Main Menu

```text
[ REGISTER PLAYER ]

[ RECOGNIZE PLAYER ]

[ PLAYER DATABASE ]

[ EXIT ]
```

### Registration Screen

Fields:

```text
NAME
NIM
```

Then:

```text
[ START FACE SCAN ]
```

### Recognition Screen

Contains:
- live camera
- nametags
- optional HUD
- recognized players
- unknown count

### Database Screen

Possible columns:

```text
PLAYER ID | NAME | NIM | EMBEDDINGS
```

---

## 24. Optional HUD

Future HUD:

```text
ONLINE PLAYERS: 3
UNKNOWN: 1

AHMAD FAUZAN
NIM: 230123001

MATCH
██████████████████░░
96%
```

This is optional and should not interfere with recognition.

---

## 25. Project Roadmap

### Phase 1 — Freeze Beta
- keep a backup
- treat it as the behavioral reference

### Phase 2 — Modularization
Extract:
- camera
- detector
- tracker
- font
- background
- nametag
- display

### Phase 3 — Database
Implement:
- JSON metadata
- embeddings directory
- player IDs
- CRUD
- duplicate NIM

### Phase 4 — Face Encoder
Implement:
- embedding extraction
- multiple embeddings per player

### Phase 5 — Matcher
Implement:
- cosine similarity
- threshold
- unknown handling

### Phase 6 — Registration
Implement:
- name/NIM form
- multi-sample capture
- quality checks
- duplicate face checks
- embedding storage

### Phase 7 — Temporal Verification
Implement:
- stable identity across frames

### Phase 8 — PySide6 GUI
Build the GUI with PySide6:
- start
- menu
- registration
- recognition
- database

Do not reintroduce PyDracula unless explicitly requested.

### Phase 9 — Integration
```text
GUI
 ↓
Controller
 ↓
Camera
 ↓
Detection
 ↓
Encoding
 ↓
Matching
 ↓
Verification
 ↓
Nametag/HUD
```

### Phase 10 — Testing
Test:
- one known person
- multiple known people
- unknown person
- duplicate NIM
- duplicate face
- bad lighting
- movement
- distance
- camera disconnect
- application close
- database persistence

---

## 26. Coding Rules

When changing MineFace:

1. Understand the architecture first.
2. Identify which module owns the requested behavior.
3. Inspect current code before replacing anything.
4. Preserve working beta behavior.
5. Make the smallest necessary change.
6. Give complete file contents when a full file is needed.
7. Always state the exact file path.
8. Include how to run/test the change.
9. Diagnose actual traceback/errors instead of guessing.
10. Do not silently change architecture.
11. Avoid unnecessary dependencies.
12. Keep Minecraft visual identity intact.
13. Do not claim a feature is tested if it has not actually been tested.

Preferred answer format:

```text
1. File to create/edit
2. Full code
3. Where to put it
4. What changed
5. How to test
```

---

## 27. Things Claude Must NOT Do

Do not:
- rewrite the whole project without request
- replace InsightFace without discussion
- train a recognition network from scratch
- treat similarity as probability
- hardcode RTSP URLs in multiple places
- open the camera at application startup
- stretch portrait video
- use one global identity for multiple faces
- force an unknown face into the closest known identity
- rely on only one registration frame
- mix GUI/database/recognition logic into one huge file
- remove beta behavior during modularization
- introduce unnecessary dependencies
- invent classes/files that conflict with the actual source
- silently change the recognition threshold
- claim exact Minecraft font licensing without verifying the actual font source

---

## 28. First Task When Continuing This Project

The immediate task is:

> **Continue modularization from the verified beta source code.**

Before writing modules:
1. inspect the actual beta source
2. preserve RTSP behavior
3. preserve face detection
4. preserve smoothing
5. preserve font handling
6. preserve background handling
7. preserve nametag rendering
8. preserve window-close behavior
9. preserve RTSP disconnect behavior

Then map the existing implementation into the modular structure.

Do not invent a new beta implementation.

---

## 29. User Preferences

The user is Indonesian.

Use:
- Bahasa Indonesia for explanations
- English/Python naming conventions in code
- direct practical explanations
- clear headings
- exact file paths
- complete code when appropriate
- minimal unnecessary theory

For project work:
- distinguish tested behavior from assumptions
- do not call something "finished" without testing
- preserve existing terminology and architecture

---

## 30. Final Mental Model

Think of MineFace as five layers:

```text
┌─────────────────────────────────────┐
│              UI / UX                │
│              PySide6                │
├─────────────────────────────────────┤
│          Application Logic          │
│          Controller / Flow          │
├─────────────────────────────────────┤
│        Face Recognition Core        │
│ Detection → Embedding → Matching   │
│              → Verification          │
├─────────────────────────────────────┤
│             Data Layer              │
│ JSON metadata + NumPy embeddings   │
├─────────────────────────────────────┤
│          Hardware / Camera          │
│       iPhone RTSP → OpenCV          │
└─────────────────────────────────────┘
```

Minecraft styling belongs mainly to the UI layer:

```text
Minecraft Theme
├── Nametag
├── Pixel Font
├── Background
├── Buttons
├── HUD
└── Player Cards
```

The recognition engine should remain independent from the Minecraft visual layer.

---

## One-Sentence Project Definition

**MineFace is a Minecraft-themed Python desktop application that uses an iPhone RTSP camera, InsightFace facial detection and embeddings, vector similarity, temporal verification, and a local player database to recognize registered students and display Minecraft-style identity nametags. The current project does not use PyDracula.**
