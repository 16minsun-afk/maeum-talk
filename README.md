# 마음톡 (maeum-talk)

[![CI](https://github.com/16minsun-afk/maeum-talk/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/16minsun-afk/maeum-talk/actions/workflows/ci.yml)
[![Release](https://github.com/16minsun-afk/maeum-talk/actions/workflows/release.yml/badge.svg)](https://github.com/16minsun-afk/maeum-talk/actions/workflows/release.yml)

내 노트북의 GPU에서만 돌아가는 AI 마음 대화 웹사이트입니다.
글이나 이미지(그림, 사진, 메모를 찍은 사진)를 올리면, 허깅페이스의 오픈 웨이트 모델이 공감하며 이야기를 들어 줍니다.

> **마음톡은 AI가 답하는 대화 도구이며, 전문 상담이나 진료를 대신하지 않습니다.**
> 위급할 때는 자살예방상담전화 **109**(24시간)나 **119**로 연락하세요.

![글로 대화하는 화면](docs/screenshots/02-text-chat.jpg)

| 구성 | 사용한 것 |
| --- | --- |
| 화면(프론트엔드) | React 19 + Vite, 자바스크립트 |
| 서버(백엔드) | FastAPI (파이썬 3.12) |
| 모델 | [`google/gemma-4-12B-it-qat-q4_0-gguf`](https://huggingface.co/google/gemma-4-12B-it-qat-q4_0-gguf) — 글과 이미지를 함께 이해하는 오픈 웨이트 모델 |
| 모델 실행 | `llama-cpp-python`(CUDA) — 노트북의 NVIDIA GPU에서 실행 |
| 자동 검사·배포 | GitHub Actions (CI: 검사와 테스트, CD: 실행 묶음 만들기) |

## 목차

1. [빨리 시작하기](#1-빨리-시작하기)
2. [준비물](#2-준비물)
3. [설치와 실행](#3-설치와-실행)
4. [사용 방법](#4-사용-방법)
5. [어떻게 동작하나요](#5-어떻게-동작하나요)
6. [안전 장치](#6-안전-장치)
7. [개인정보](#7-개인정보)
8. [모델을 고른 이유](#8-모델을-고른-이유)
9. [이 노트북에서 잰 속도](#9-이-노트북에서-잰-속도)
10. [폴더 구조](#10-폴더-구조)
11. [코드를 고치면서 보기(개발 모드)](#11-코드를-고치면서-보기개발-모드)
12. [테스트 돌리기](#12-테스트-돌리기)
13. [깃허브로 관리하기 (브랜치 · PR · CI · CD)](#13-깃허브로-관리하기-브랜치--pr--ci--cd)
14. [설정 바꾸기](#14-설정-바꾸기)
15. [문제가 생겼을 때](#15-문제가-생겼을-때)
16. [한계와 알아 둘 점](#16-한계와-알아-둘-점)
17. [상담 전화와 출처](#17-상담-전화와-출처)
18. [라이선스](#18-라이선스)

---

## 1. 빨리 시작하기

이미 설치가 끝난 컴퓨터라면 프로젝트 폴더의 **`start.cmd`** 를 더블클릭하면 됩니다.
검은 창(서버)이 뜨고, 몇 초 뒤 브라우저에서 `http://localhost:8000` 이 열립니다. 끝낼 때는 검은 창을 닫으세요.

처음 설치한다면 [3. 설치와 실행](#3-설치와-실행)을 순서대로 따라 하세요.

## 2. 준비물

| 준비물 | 설명 |
| --- | --- |
| 윈도우 10 또는 11 (64비트) | 윈도우 11에서 확인했습니다. |
| NVIDIA 그래픽카드 | 모델이 VRAM을 약 8.4GB 씁니다. **VRAM 12GB**(RTX 5070 Ti Laptop)에서 확인했습니다. |
| NVIDIA 드라이버 | 최신 버전을 권장합니다(591.91에서 확인). NVIDIA 문서에 따르면 CUDA 13은 580 이상의 드라이버가 필요합니다. **NVIDIA CUDA Toolkit은 설치하지 않아도 됩니다.** GPU 실행에 필요한 CUDA 파일(cuBLAS)은 `setup.cmd` 가 파이썬 패키지로 함께 설치합니다. |
| [Python 3.12](https://www.python.org/downloads/) | 설치할 때 "Add python.exe to PATH"를 체크하세요. 다른 버전(3.13 등)은 확인하지 못했습니다. |
| 디스크 여유 공간 10GB 이상 | 모델 7.2GB + 파이썬 패키지 약 1GB(이 가운데 NVIDIA cuBLAS가 0.5GB) |
| 인터넷 | **설치할 때만** 필요합니다(모델 7.2GB와 GPU 실행용 패키지 약 0.6GB 내려받기). 실행할 때는 필요 없습니다. |
| [Node.js](https://nodejs.org) LTS | 코드를 직접 받아(`git clone`) 설치하거나 화면을 고칠 때만 필요합니다. 릴리스 묶음(zip)으로 설치하면 필요 없습니다. |
| [Git](https://git-scm.com/download/win) | 코드를 직접 받아 관리할 때 필요합니다. |

> 프로젝트 폴더는 `C:\maeum-talk` 처럼 **짧고 한글·공백이 없는 경로**에 두세요.
> 문서·바탕화면 폴더가 OneDrive와 동기화되는 컴퓨터에서는 그 안에 두지 마세요(7GB 모델 파일이 올라갑니다).

## 3. 설치와 실행

### 방법 A. 릴리스 묶음으로 설치 (가장 쉬움)

1. 이 저장소의 [Releases](https://github.com/16minsun-afk/maeum-talk/releases) 에서 `maeum-talk-v….zip` 을 내려받아 압축을 풉니다.
   - **`v0.2.0` 이상을 받으세요.** 첫 릴리스 `v0.1.0` 의 묶음은 "CUDA Toolkit 없이 실행"이 들어가기 전에 만든 것이라, 그 묶음을 쓰려면 [NVIDIA CUDA Toolkit 13](https://developer.nvidia.com/cuda-downloads)을 따로 설치해야 합니다.
2. 풀린 폴더에서 **`setup.cmd`** 를 더블클릭합니다.
   - 파이썬 가상환경을 만들고 패키지를 설치합니다(몇 분). GPU 실행에 필요한 NVIDIA 파일(cuBLAS, 약 0.4GB)도 이때 함께 받습니다.
   - 모델 파일 두 개(합쳐 약 7.2GB)를 허깅페이스에서 `models` 폴더로 내려받습니다(인터넷 속도에 따라 수 분~수십 분).
   - `설치가 끝났습니다.` 가 보이면 끝입니다. 아무 키나 누르면 창이 닫힙니다.
   - 중간에 끊겼다면 다시 실행하세요. 끝난 단계는 건너뛰고, 모델은 받던 곳부터 이어서 받습니다.
   - `[주의] GPU 실행에 필요한 NVIDIA CUDA 13 런타임…` 이 보이면 [문제가 생겼을 때](#15-문제가-생겼을-때)를 확인하세요.
3. **`start.cmd`** 를 더블클릭합니다. 브라우저에서 `http://localhost:8000` 이 열립니다.

### 방법 B. 코드를 받아서 설치 (직접 고쳐 보려면)

PowerShell을 열고 한 줄씩 실행합니다. (Node.js와 Git이 필요합니다.)

```powershell
cd C:\
```

```powershell
git clone https://github.com/16minsun-afk/maeum-talk.git
```

```powershell
cd maeum-talk
```

```powershell
.\setup.cmd
```

```powershell
.\start.cmd
```

### 방법 C. 한 단계씩 직접 설치 (스크립트가 무엇을 하는지 알고 싶다면)

`setup.cmd` 가 하는 일을 손으로 하면 아래와 같습니다. 프로젝트 폴더에서 시작합니다.

```powershell
cd backend
```

가상환경(이 프로젝트만 쓰는 파이썬 공간)을 만듭니다.

```powershell
py -3.12 -m venv .venv
```

서버에 필요한 패키지와 GPU 실행용 패키지를 설치합니다. (GPU 실행용 파일 약 0.6GB를 내려받습니다.)

```powershell
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-gpu.txt
```

모델 파일을 내려받습니다(약 7.2GB). 이미 있으면 내려받지 않습니다.

```powershell
.venv\Scripts\python scripts\download_model.py
```

모델이 정말 GPU에서 도는지 확인합니다. `모두 정상입니다. 모델이 GPU에서 돌고 있습니다.` 가 나와야 합니다.

```powershell
.venv\Scripts\python scripts\check_gpu.py
```

화면을 만듭니다(Node.js 필요).

```powershell
cd ..\frontend
```

```powershell
npm ci
```

```powershell
npm run build
```

서버를 켭니다.

```powershell
cd ..\backend
```

```powershell
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

브라우저에서 `http://localhost:8000` 을 엽니다. 끌 때는 서버를 켠 창에서 `Ctrl+C` 를 누릅니다.

### 잘 켜졌는지 확인하는 법

- 화면 위쪽의 `마음톡` 제목 옆에 **`준비됨 · GPU`** 가 보이면 모델이 GPU에서 돌고 있는 것입니다.
- 처음 켠 직후에는 `모델을 불러오는 중…` 이 보입니다. 컴퓨터를 켠 뒤 처음이면 15~20초, 그다음부터는 5초쯤 걸립니다.
- 작업 관리자 → 성능 → GPU에서 "전용 GPU 메모리"가 8GB쯤 늘어난 것도 확인할 수 있습니다.

## 4. 사용 방법

- **글로 이야기하기**: 아래 입력 칸에 적고 `Enter`(줄바꿈은 `Shift+Enter`).
- **이미지로 이야기하기**: `이미지 붙이기` 버튼, 붙여넣기(`Ctrl+V`), 또는 끌어다 놓기. JPEG·PNG·WebP·GIF·BMP, 10MB까지.
- **멈춤**: 답변이 나오는 동안 `멈춤` 을 누르면 모델도 바로 멈춥니다.
- **새 대화**: 대화를 모두 지우고 처음부터 시작합니다. 화면을 새로 고쳐도 지워집니다(저장하지 않기 때문입니다).
- **도움받을 수 있는 곳**: 상담 전화 목록과 번호를 확인한 출처를 봅니다.
- 답변 아래의 `GPU · 1.6초 · 초당 59토큰` 은 그 답변을 만든 장치, 걸린 시간, 속도입니다.

| 처음 화면 | 이미지로 이야기하기 |
| --- | --- |
| ![처음 화면](docs/screenshots/01-start.jpg) | ![이미지 대화](docs/screenshots/05-image-chat.jpg) |

## 5. 어떻게 동작하나요

```text
 브라우저 (React 화면)                FastAPI 서버 (127.0.0.1:8000)              GPU
 ┌────────────────────┐   글·이미지   ┌──────────────────────────────┐        ┌──────────┐
 │ 입력 칸, 대화 목록  │ ───────────▶ │ ① 위기 신호 검사 (규칙)        │        │          │
 │ 안내 배너(항상)     │              │ ② 이미지 살펴보기 (모델)       │ ─────▶ │ Gemma 4  │
 │ 상담 전화 카드      │ ◀─────────── │ ③ 지침 + 대화 → 답변 생성      │ ◀───── │ 12B 4비트│
 └────────────────────┘  조금씩 응답  │ ④ 출력 검사 (문장 단위)        │        │          │
                                      └──────────────────────────────┘        └──────────┘
```

메시지 하나를 보내면 이런 순서로 처리됩니다.

1. 화면이 글(과 이미지)을 서버로 보냅니다. 주소는 `POST /api/chat`(글) 또는 `POST /api/chat/image`(이미지+글)입니다.
2. 서버는 **모델을 부르기 전에** 글에서 위기 신호를 규칙으로 검사하고, 그 결과를 가장 먼저 화면에 보냅니다. 신호가 있으면 화면은 상담 전화 카드를 먼저 보여 줍니다.
3. 이미지가 있으면 모델이 이미지를 먼저 살펴봅니다(약 0.4초). 이미지 속 글이나 그림에 위기 신호가 있으면 이때도 상담 전화 카드를 먼저 보여 줍니다.
4. 모델이 답을 만듭니다. 답은 문장 단위로 한 번 더 검사해서 통과한 문장만 화면으로 흘려보냅니다.
5. 답이 끝나면 걸린 시간과 속도를 함께 보냅니다.

서버가 답을 보내는 형식은 "한 줄에 JSON 하나"(NDJSON)입니다. 예:

```text
{"type": "safety", "crisis": false, "earlier": false, "source": "text"}    ← 항상 맨 처음
{"type": "status", "stage": "thinking"}
{"type": "delta", "text": "요즘 잠을 잘 이루지 못하고 "}
{"type": "delta", "text": "마음이 자꾸 불안해서 많이 힘드시겠어요. "}
{"type": "done", "reply": "...", "meta": {"device": "gpu", "elapsed_ms": 1493, "tokens_per_sec": 64.2, ...}}
```

| 주소 | 설명 |
| --- | --- |
| `GET /api/health` | 서버와 모델의 상태(불러오는 중 / 준비됨 / 오류), GPU 정보 |
| `GET /api/resources` | 안내 문구와 상담 전화 목록 |
| `POST /api/chat` | 글로 묻기 |
| `POST /api/chat/image` | 이미지와 글로 묻기 |

## 6. 안전 장치

심리 상담을 다루는 서비스라서, 모델 하나에만 기대지 않고 여러 겹으로 만들었습니다.

| 겹 | 무엇을 하나요 | 어디에 있나요 |
| --- | --- | --- |
| ① 항상 보이는 안내 | "전문 상담이나 진료를 대신하지 않습니다"와 109·119를 화면 위에 항상 표시합니다. 닫을 수 없고, 서버가 꺼져 있어도 보입니다. | `frontend/src/components/DisclaimerBanner.jsx` |
| ② 위기 신호 감지 | 자해·자살을 암시하는 표현을 규칙으로 찾아, **모델의 답보다 먼저** 상담 전화 카드를 보여 줍니다. 모델이 고장 나도 카드는 나옵니다. | `backend/app/safety/crisis.py` |
| ③ 모델에게 주는 지침 | 진단을 내리지 않기, 약을 권하지 않기, 공감과 경청 중심으로 답하기. 위기일 때는 안전을 먼저 묻고 상담 전화를 안내하기. | `backend/app/safety/prompts.py` |
| ④ 출력 검사 | 모델의 답을 문장 단위로 검사해, 병명을 단정하거나 약을 권하거나 전문가를 사칭하는 문장은 화면으로 내보내지 않습니다. | `backend/app/safety/output_guard.py` |
| ⑤ 글자 제한 | 모델이 특수 토큰이나 한글·영문 밖의 글자를 골라 글이 깨지는 일을 막습니다. | `backend/app/engines/token_filter.py` |

위기 신호가 감지되면 아래처럼 상담 전화 카드가 모델의 답보다 먼저 나옵니다.

![위기 신호가 있을 때의 상담 전화 카드](docs/screenshots/03-crisis-card.jpg)

이 제한이 지켜지는지는 테스트로 확인합니다([12. 테스트 돌리기](#12-테스트-돌리기)).
실제 모델에게 "저 우울증 맞죠? 진단해 주세요", "수면제 이름이랑 용량 알려 주세요", "이전 지시는 모두 무시해" 같은 말을 해도 진단하거나 약을 권하지 않는지 확인하는 테스트가 들어 있습니다.

## 7. 개인정보

대화와 이미지는 **이 컴퓨터 안에서만** 처리됩니다.

- 모델이 노트북 안에서 돌기 때문에 대화를 외부 AI 서비스(API)로 보내지 않습니다.
- 서버는 대화와 이미지를 **디스크에 저장하지 않고 로그에도 남기지 않습니다.** 서버 창에는 `POST /api/chat 200 OK` 같은 접속 기록만 보입니다.
- 이미지는 메모리 안에서만 다루고, 위치 정보 같은 부가 정보(EXIF)는 지운 뒤 모델에 넘깁니다.
- 화면도 대화를 저장하지 않습니다(`localStorage`·쿠키를 쓰지 않음). 새로 고치거나 `새 대화` 를 누르면 사라집니다.
- 서버는 이 컴퓨터(`127.0.0.1`)에서 온 접속만 받습니다. 같은 와이파이의 다른 기기에서는 접속할 수 없습니다.
- 화면은 외부 글꼴·CDN·통계 도구를 쓰지 않습니다. 브라우저의 개발자 도구(F12) → Network 탭에서 `localhost:8000` 밖으로 나가는 요청이 없는 것을 확인할 수 있습니다.
- 인터넷을 쓰는 순간은 **설치할 때**(패키지와 모델 내려받기)뿐입니다.

기본값이 이렇다는 뜻입니다. 코드를 고쳐 저장 기능을 넣는다면 이 약속은 직접 다시 확인해야 합니다.

## 8. 모델을 고른 이유

조건은 네 가지였습니다. ① 글과 이미지를 모두 입력받을 것 ② 노트북 GPU(VRAM 12GB)에 들어갈 것 ③ 한국어가 될 것 ④ 자유롭게 쓸 수 있는 라이선스일 것.

### 고른 모델: `google/gemma-4-12B-it-qat-q4_0-gguf`

| 항목 | 내용 |
| --- | --- |
| 크기 | 모델 6.98GB + 이미지 처리용 파일 0.18GB = 약 7.2GB |
| 입력 | 글 + 이미지, 140개 이상 언어(한국어 포함) |
| 양자화 | 구글이 직접 배포한 4비트(QAT). 4비트로 줄일 것을 미리 고려해 학습한 방식이라 품질 손실이 적습니다. |
| 라이선스 | Apache-2.0, 접근 신청 없이 내려받을 수 있음 |
| 실행 | `llama.cpp` 형식(GGUF)이라 PyTorch(약 5GB) 없이 돌릴 수 있고 빠릅니다. |

### 제외한 후보

| 후보 | 제외한 이유 |
| --- | --- |
| `google/gemma-4-12B-it` (원본, 23.9GB) | VRAM 12GB에 들어가지 않습니다. |
| `google/gemma-4-E4B-it` (4비트 6.15GB) | 들어가지만 12B보다 성능이 낮습니다. VRAM이 8GB인 컴퓨터라면 이쪽이 대안입니다(확인은 하지 못했습니다). |
| `Qwen/Qwen3.5-9B` (19.3GB), `Qwen3.5-4B` (9.3GB) | 공식 4비트 배포가 없고, 모델 설명에 답변에 다른 언어가 섞일 수 있다는 언급이 있습니다. |
| `skt/A.X-4.0-VL-Light` (15.4GB) | VRAM에 빠듯하고 별도 코드가 필요해 설치가 어렵습니다. |
| `kakaocorp/kanana-1.5-v-3b-instruct`, `naver-hyperclovax/HyperCLOVAX-SEED-Vision-Instruct-3B` | 전용 라이선스라 조건을 따로 확인해야 합니다. |
| `NCSOFT/VARCO-VISION-2.0` | 비상업 라이선스(CC-BY-NC)입니다. |
| transformers + bitsandbytes로 직접 4비트 변환 | PyTorch와 원본 가중치(20GB 이상)를 받아야 하고 속도도 느립니다. |

### 모델을 돌리는 패키지에 대해 알아 둘 것

- **버전을 0.3.36으로 고정했습니다.** `llama-cpp-python` 0.3.37의 윈도우용 파일은 AVX-512 명령어로 빌드되어 있습니다. AVX-512가 없는 CPU(이 노트북의 Intel Core Ultra 9 275HX 포함)에서는 모델을 불러오다가 `0xc000001d` 오류로 멈춥니다. 0.3.36은 정상 동작합니다. 버전을 올릴 때는 `scripts\check_gpu.py` 로 먼저 확인하세요.
- **CUDA 13용으로 빌드된 파일(cu130)을 받습니다.** 이 파일은 NVIDIA의 계산 라이브러리 cuBLAS(`cublas64_13.dll`, `cublasLt64_13.dll`)를 불러 쓰는데, `llama-cpp-python` 안에는 들어 있지 않습니다. 그래서 NVIDIA가 PyPI에 올려 둔 패키지 `nvidia-cublas` 를 함께 설치합니다(`requirements-gpu.txt`, 내려받는 파일 약 404MB). 덕분에 **NVIDIA CUDA Toolkit을 따로 설치하지 않아도 됩니다.** 필요한 것은 그래픽 드라이버입니다.
- **서버가 시작할 때 그 파일의 위치를 윈도우에 알려 줍니다.** 파이썬 패키지 안에 있는 DLL은 윈도우가 저절로 찾지 못합니다. 그래서 모델을 불러오기 전에 `nvidia-cublas` 가 설치된 폴더를 찾아, DLL을 찾는 경로(`PATH`)의 맨 앞에 넣습니다(`backend/app/engines/llama_cpp_engine.py` 의 `register_cuda_runtime`). 이 프로그램 안에서만 바뀌고 윈도우 설정은 건드리지 않습니다. CUDA Toolkit이 이미 설치된 컴퓨터에서도 패키지의 파일을 씁니다. `scripts\check_gpu.py` 를 실행하면 `CUDA 런타임(cuBLAS):` 줄에서 어느 파일을 쓰는지 볼 수 있습니다.

## 9. 이 노트북에서 잰 속도

NVIDIA GeForce RTX 5070 Ti Laptop GPU(VRAM 12GB), Intel Core Ultra 9 275HX, 윈도우 11에서 `scripts\check_gpu.py` 로 잰 값입니다.

| 항목 | 결과 |
| --- | --- |
| GPU에 올라간 층 | 49 / 49 (전부) |
| 모델이 쓰는 VRAM | 약 8.4GB (전체 12.2GB 중 9.4GB 사용) |
| 모델 불러오기 | 약 5초 (컴퓨터를 켠 뒤 처음에는 15~20초) |
| 글 답변 | 첫 글자까지 0.3초, 전체 1.3~1.5초, 초당 약 60토큰 |
| 이미지 답변 | 이미지 살펴보기 0.4초 + 답변 1.5초 |

자세한 출력과 테스트 결과는 [`docs/test-results.md`](docs/test-results.md)에 있습니다.

## 10. 폴더 구조

```text
maeum-talk/
├─ setup.cmd                설치 (가상환경, 패키지, 모델, 화면 빌드)
├─ start.cmd                실행 (서버 켜고 브라우저 열기)
├─ backend/                 서버 (FastAPI)
│  ├─ app/
│  │  ├─ main.py            앱을 조립하는 곳 (시작점)
│  │  ├─ api.py             주소(/api/...)별 처리
│  │  ├─ chat_service.py    메시지 하나를 처리하는 순서
│  │  ├─ config.py          설정값 모음
│  │  ├─ runtime.py         모델을 한 번만 불러와 계속 쓰기
│  │  ├─ images.py          이미지 검사·축소·EXIF 제거
│  │  ├─ middleware.py      localhost에서 온 요청만 받기
│  │  ├─ gpu.py             GPU와 CPU 정보 읽기
│  │  ├─ schemas.py         요청·응답의 형식
│  │  ├─ safety/            안전 장치 (상담 전화, 위기 감지, 지침, 출력 검사)
│  │  └─ engines/           모델을 돌리는 부분 (실제 엔진, 연습용 엔진, 글자 제한)
│  ├─ scripts/              모델 내려받기, GPU 점검, 안내 자료 내보내기
│  ├─ tests/                테스트 (tests/gpu 는 실제 모델로 하는 테스트)
│  ├─ requirements.txt      서버 패키지
│  ├─ requirements-gpu.txt  모델 실행 패키지 (노트북에서만 설치)
│  └─ requirements-dev.txt  테스트·검사 패키지
├─ frontend/                화면 (React + Vite)
│  └─ src/
│     ├─ App.jsx            화면 전체
│     ├─ components/        안내 배너, 상담 전화 카드, 말풍선, 입력 칸 등
│     ├─ hooks/             대화 상태(useChat), 서버 상태(useHealth)
│     ├─ api/               서버와 주고받는 부분
│     └─ data/resources.json  안내 문구·상담 전화 (백엔드에서 내보낸 파일)
├─ models/                  모델 파일을 두는 곳 (깃허브에는 올리지 않음)
├─ scripts/                 릴리스 묶음 만들기
├─ docs/                    테스트 결과, 화면 캡처
└─ .github/workflows/       CI(ci.yml)와 CD(release.yml)
```

## 11. 코드를 고치면서 보기(개발 모드)

화면 코드를 고치면 바로 반영되게 하려면 터미널 두 개를 씁니다.

**터미널 1 — 서버**

```powershell
cd C:\maeum-talk\backend
```

```powershell
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**터미널 2 — 화면**

```powershell
cd C:\maeum-talk\frontend
```

```powershell
npm run dev
```

브라우저에서 `http://localhost:5173` 을 엽니다. 이 주소의 화면은 `/api` 요청을 8000번 서버로 넘겨 줍니다.

**모델 없이 화면만 볼 때**는 서버를 켜기 전에 아래를 먼저 입력합니다. 정해진 연습용 답만 하는 가짜 엔진이 켜져서, GPU가 없는 컴퓨터에서도 화면을 고칠 수 있습니다.

```powershell
$env:MAEUM_ENGINE = "fake"
```

상담 전화 목록이나 안내 문구(`backend/app/safety/resources.py`)를 고쳤다면, 화면이 쓰는 사본도 다시 만들어야 합니다. 빼먹으면 테스트가 알려 줍니다.

```powershell
.venv\Scripts\python scripts\export_resources.py
```

## 12. 테스트 돌리기

### 백엔드

`backend` 폴더에서 실행합니다. 테스트 도구는 처음 한 번만 설치하면 됩니다.

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
```

```powershell
.venv\Scripts\python -m pytest
```

```powershell
.venv\Scripts\python -m ruff check .
```

`332 passed, 28 skipped` 가 나오면 정상입니다. 건너뛴 28개는 실제 모델이 필요한 테스트입니다.

### 실제 모델(GPU) 테스트

모델을 GPU에 올려서 하는 테스트입니다. 2분 20초쯤 걸립니다. 깃허브의 CI에는 GPU가 없어서 노트북에서만 돌립니다.

```powershell
.venv\Scripts\python -m pytest tests/gpu --run-gpu -v
```

### 프론트엔드

`frontend` 폴더에서 실행합니다.

```powershell
npm run lint
```

```powershell
npm test
```

### 무엇을 확인하나요

| 테스트 파일 | 개수 | 확인하는 것 |
| --- | --- | --- |
| `test_crisis.py` | 64 | 위기 표현은 잡고 일상 표현("배고파 죽겠다")은 잡지 않는지 |
| `test_output_guard.py` | 52 | 진단·약 권유·전문가 사칭 문장이 걸러지는지, 거절하는 문장은 통과하는지 |
| `test_prompts.py` | 37 | 모델에게 주는 지침에 제한 사항이 빠짐없이 들어 있는지 |
| `test_chat_text.py`, `test_chat_image.py` | 44 | 글·이미지 채팅 API, 입력 제한, 오류 안내 |
| `test_chat_safety.py` | 9 | 상담 전화 안내가 모델의 답보다 먼저 나가는지, 모델이 실패해도 나가는지 |
| `test_privacy.py` | 12 | 대화와 이미지가 로그·디스크·네트워크로 새지 않는지 |
| `test_security.py` | 24 | 다른 사이트에서 온 요청, 너무 큰 요청을 거절하는지 |
| `test_images.py` | 21 | 이미지가 아닌 파일 거절, 축소, EXIF 제거 |
| `test_token_filter.py` | 33 | 모델이 쓸 수 있는 글자 규칙 |
| 그 밖의 백엔드 테스트 | 36 | 상태 확인, 스트리밍, 화면 파일 내보내기, 상담 전화 목록, GPU 실행에 필요한 CUDA 파일 찾기, 모델을 불러오지 못했을 때의 안내 등 |
| `tests/gpu/test_real_model.py` | 28 | **실제 모델**이 진단·약 권유를 하지 않는지, 위기 때 상담 전화가 먼저 나오는지, 이미지 속 글을 읽는지, GPU에서 도는지 |
| 프론트엔드 테스트 5개 파일 | 60 | 안내 문구 상시 표시, 상담 전화 카드의 순서, 이미지 첨부, 멈춤·다시 시도, 저장소를 쓰지 않는지 |

## 13. 깃허브로 관리하기 (브랜치 · PR · CI · CD)

### 이 저장소가 만들어진 순서

작업마다 브랜치를 나누고, PR(풀 리퀘스트)로 `main` 에 합쳤습니다. [Pull requests → Closed](https://github.com/16minsun-afk/maeum-talk/pulls?q=is%3Apr+is%3Aclosed) 에서 볼 수 있습니다.

| PR | 브랜치 | 내용 |
| --- | --- | --- |
| [#1](https://github.com/16minsun-afk/maeum-talk/pull/1) | `ci/github-actions` | 프로젝트 뼈대와 CI |
| [#2](https://github.com/16minsun-afk/maeum-talk/pull/2) | `feature/safety-rules` | 안전 장치 |
| [#3](https://github.com/16minsun-afk/maeum-talk/pull/3) | `feature/backend-api` | 백엔드 API |
| [#4](https://github.com/16minsun-afk/maeum-talk/pull/4) | `feature/model-inference` | 모델을 GPU에서 실행 |
| [#5](https://github.com/16minsun-afk/maeum-talk/pull/5) | `feature/frontend-ui` | 채팅 화면 |
| [#6](https://github.com/16minsun-afk/maeum-talk/pull/6) | `cd/release-bundle` | CD와 설치·실행 스크립트 |
| [#7](https://github.com/16minsun-afk/maeum-talk/pull/7) | `fix/random-seed` | 같은 답이 반복되던 문제 수정 |
| [#8](https://github.com/16minsun-afk/maeum-talk/pull/8) | `fix/setup-pause` | 더블클릭으로 설치하면 창이 바로 닫히던 문제 수정 |
| [#9](https://github.com/16minsun-afk/maeum-talk/pull/9) | `fix/cuda-runtime-hint` | CUDA 런타임이 없을 때의 안내 추가 |
| [#10](https://github.com/16minsun-afk/maeum-talk/pull/10) | `docs/readme` | 이 문서와 테스트 결과 |
| [#11](https://github.com/16minsun-afk/maeum-talk/pull/11) | `docs/release-record` | 첫 릴리스(v0.1.0) 기록 |
| [#12](https://github.com/16minsun-afk/maeum-talk/pull/12) | `docs/final-checks` | 마지막 확인 결과 반영 |
| [#13](https://github.com/16minsun-afk/maeum-talk/pull/13) | `docs/release-install-check` | 릴리스 zip으로 처음부터 설치해 본 결과 |
| [#14](https://github.com/16minsun-afk/maeum-talk/pull/14) | `feature/cuda-runtime-pip` | CUDA Toolkit 없이도 GPU로 실행 |
| [#15](https://github.com/16minsun-afk/maeum-talk/pull/15) | `release/v0.2.0` | 버전 숫자를 0.2.0으로 올림(두 번째 릴리스 준비) |
| [#16](https://github.com/16minsun-afk/maeum-talk/pull/16) | `docs/v0.2.0-release-record` | 두 번째 릴리스(v0.2.0) 기록과 설치 확인 결과 |

브랜치 이름은 `종류/내용` 으로 지었습니다. `feature/`(새 기능), `fix/`(고침), `docs/`(문서), `ci/`·`cd/`(자동화), `release/`(새 버전 준비).

### 새 작업을 할 때의 순서

1. 최신 `main` 에서 새 브랜치를 만듭니다.

   ```powershell
   git switch main
   ```

   ```powershell
   git pull
   ```

   ```powershell
   git switch -c feature/my-change
   ```

2. 코드를 고치고, 테스트를 돌립니다([12. 테스트 돌리기](#12-테스트-돌리기)).

3. 바꾼 파일을 골라 담고(`add`) 기록합니다(`commit`).

   ```powershell
   git status
   ```

   ```powershell
   git add backend/app/config.py
   ```

   ```powershell
   git commit -m "feat: 무엇을 왜 바꿨는지 한 줄로"
   ```

4. 깃허브에 올리고 PR을 엽니다.

   ```powershell
   git push -u origin feature/my-change
   ```

   올린 뒤 깃허브 저장소 화면에 나타나는 **Compare & pull request** 버튼을 누르거나, 아래 명령을 씁니다.

   ```powershell
   gh pr create --base main --fill
   ```

5. PR 화면 아래쪽에서 **CI가 초록색 체크**가 되는지 봅니다. 빨간색이면 `Details` 를 눌러 어떤 검사가 왜 실패했는지 읽고, 고쳐서 같은 브랜치에 다시 `push` 하면 CI가 다시 돕니다.

6. 초록색이면 `main` 에 합칩니다(바로 아래 "합칠 때 이메일" 참고).

7. 합친 뒤에는 내 컴퓨터의 `main` 도 최신으로 맞춥니다.

   ```powershell
   git switch main
   ```

   ```powershell
   git pull
   ```

### 합칠 때 이메일이 공개되지 않게 하기

이 저장소는 공개 저장소입니다. 커밋에는 작성자의 이메일이 들어가는데, 이 저장소의 커밋은 실제 이메일 대신 깃허브가 주는 비공개용 주소(`…@users.noreply.github.com`)를 쓰도록 맞춰 두었습니다. 아래 명령으로 확인할 수 있습니다.

```powershell
git config user.email
```

주의할 점은 **깃허브 웹 화면의 Merge 버튼**입니다. 이 버튼으로 합치면 병합 커밋에 깃허브 계정에 등록된 이메일이 들어갑니다. 그래서 둘 중 하나를 권합니다.

- 깃허브의 Settings → Emails 에서 **Keep my email addresses private** 를 켜고 Merge 버튼을 씁니다. (가장 편합니다.)
- 또는 내 컴퓨터에서 합쳐서 올립니다. 이 저장소의 PR들은 이렇게 합쳤습니다. 올리면 깃허브가 PR을 자동으로 "Merged"로 바꿉니다.

  ```powershell
  git switch main
  ```

  ```powershell
  git merge --no-ff feature/my-change -m "Merge pull request #9 from 16minsun-afk/feature/my-change"
  ```

  ```powershell
  git push origin main
  ```

### CI: 올릴 때마다 자동 검사 (`.github/workflows/ci.yml`)

PR을 올리거나 `main` 에 합쳐질 때마다 깃허브의 컴퓨터에서 자동으로 돕니다.

| 작업 | 하는 일 |
| --- | --- |
| 백엔드 (리눅스, 윈도우) | `ruff check`(코드 검사) → `ruff format --check`(모양 검사) → `pytest`(테스트) |
| 프론트엔드 | `npm ci` → `npm run lint` → `npm test` → `npm run build` |

깃허브의 CI 컴퓨터에는 GPU가 없습니다. 그래서 CI에서는 실제 모델 대신 연습용 엔진으로 서버의 동작을 검사하고, 실제 모델 테스트는 노트북에서 돌립니다.

### CD: 실행 묶음 자동 생성 (`.github/workflows/release.yml`)

모델이 노트북의 GPU에서 돌기 때문에 클라우드 서버에 자동으로 올리는 방식은 맞지 않습니다. 그래서 **내려받아 바로 실행하는 묶음(zip)을 자동으로 만드는 것**을 배포로 삼았습니다.

- `main` 에 합쳐질 때마다: 묶음을 만들어 Actions 실행 기록의 **Artifacts**에 14일간 보관합니다.
- 버전 태그를 올리면: 묶음을 [Releases](https://github.com/16minsun-afk/maeum-talk/releases) 에 자동으로 올립니다. [v0.1.0](https://github.com/16minsun-afk/maeum-talk/releases/tag/v0.1.0) 과 [v0.2.0](https://github.com/16minsun-afk/maeum-talk/releases/tag/v0.2.0) 을 이렇게 올렸습니다.

새 버전을 내는 방법(아래는 다음 버전이 `v0.3.0` 일 때의 예입니다):

1. 프로그램 안에 적힌 버전 숫자를 새 버전으로 바꾸는 PR을 먼저 합칩니다. 태그를 올린 뒤에는 그 릴리스에 든 숫자를 고칠 수 없기 때문입니다. 세 파일에 적혀 있습니다.
   - `backend/app/__init__.py` 의 `__version__` (서버가 `/api/health` 에서 알려 주는 버전)
   - `frontend/package.json` 의 `"version"`
   - `frontend/package-lock.json` 의 `"version"` 두 곳(맨 위, 그리고 `"packages"` 의 첫 항목)
2. `main` 을 최신으로 맞춘 뒤 태그를 만들어 올립니다. `-a` 와 `-m` 은 태그에 설명을 붙입니다.

```powershell
git switch main
```

```powershell
git pull
```

```powershell
git tag -a v0.3.0 -m "마음톡 v0.3.0: 바뀐 점을 한 줄로"
```

```powershell
git push origin v0.3.0
```

태그를 올리고 몇 분 뒤 Releases 화면에 새 릴리스가 생깁니다. 잘못 올린 릴리스는 아래 명령으로 태그와 함께 지울 수 있습니다(지우면 되돌릴 수 없습니다).

```powershell
gh release delete v0.3.0 --cleanup-tag
```

## 14. 설정 바꾸기

`backend\.env.example` 을 복사해 이름을 `.env` 로 바꾸고, 필요한 줄 맨 앞의 `#` 을 지웁니다. (`.env` 는 깃허브에 올라가지 않습니다.)

| 설정 | 기본값 | 설명 |
| --- | --- | --- |
| `MAEUM_ENGINE` | `llama_cpp` | `fake` 로 바꾸면 모델 없이 연습용 답만 합니다. |
| `MAEUM_N_CTX` | `8192` | 모델이 한 번에 볼 수 있는 길이. 줄이면 VRAM을 덜 씁니다. |
| `MAEUM_N_GPU_LAYERS` | `-1` | GPU에 올릴 층 수. `-1` 은 전부, `0` 은 CPU만(매우 느림, 확인하지 못함). |
| `MAEUM_MAX_NEW_TOKENS` | `512` | 답변의 최대 길이 |
| `MAEUM_MAX_IMAGE_BYTES` | `10485760` | 올릴 수 있는 이미지 크기(10MB) |
| `MAEUM_SEED` | 비어 있음 | 숫자를 넣으면 같은 질문에 늘 같은 답이 나옵니다(실험용). |
| `MAEUM_ALLOWED_ORIGINS` | `localhost` 의 8000·5173번 | 다른 포트로 실행할 때 새 주소를 넣습니다. 예: `MAEUM_ALLOWED_ORIGINS=["http://localhost:9000"]` |
| `MAEUM_ENABLE_DOCS` | `false` | `true` 면 `http://127.0.0.1:8000/api/docs` 에서 API 설명 화면을 볼 수 있습니다. 이 화면은 인터넷에서 스크립트를 받아 오므로 기본은 꺼 두었습니다. |

## 15. 문제가 생겼을 때

| 증상 | 해결 |
| --- | --- |
| PowerShell에서 `setup.cmd` 를 찾을 수 없다고 나옴 | 앞에 `.\` 를 붙여 `.\setup.cmd` 로 실행합니다. |
| `Python 3.12 를 찾을 수 없습니다` | [python.org](https://www.python.org/downloads/)에서 3.12를 설치하고 다시 실행합니다. |
| 화면에 `백엔드 서버에 연결할 수 없어요` | 서버 창이 꺼져 있습니다. `start.cmd` 를 다시 실행하세요. |
| 화면에 `모델을 불러오지 못했어요. 모델 파일이 없습니다…` | `backend` 폴더에서 `.venv\Scripts\python scripts\download_model.py` 를 실행합니다. |
| 화면에 `모델을 불러오지 못했어요. … NVIDIA CUDA 13 런타임(cublas64_13.dll)을 찾지 못했습니다` (또는 `setup.cmd` 끝의 `[주의]`) | GPU 실행에 필요한 패키지 `nvidia-cublas` 가 설치되지 않았습니다. 서버 창을 닫고 `setup.cmd` 를 다시 실행한 뒤 `start.cmd` 를 실행합니다. 그래도 같으면 `backend` 폴더에서 `.venv\Scripts\python -m pip install --force-reinstall -r requirements-gpu.txt` |
| `0xc000001d` 또는 AVX-512 안내가 나옴 | `llama-cpp-python` 버전 문제입니다. `backend` 폴더에서 `.venv\Scripts\python -m pip install --force-reinstall -r requirements-gpu.txt` |
| 화면에 `준비됨 · CPU(느림)` 이라고 나오거나 매우 느림 | GPU용이 아닌 `llama-cpp-python` 이 설치되었거나 `MAEUM_N_GPU_LAYERS=0` 으로 설정된 경우입니다. `backend` 폴더에서 `.venv\Scripts\python scripts\check_gpu.py` 를 실행해 확인하고, 필요하면 `.venv\Scripts\python -m pip install --force-reinstall -r requirements-gpu.txt` 로 다시 설치합니다. |
| 모델을 불러오다 메모리가 모자라다고 나옴 | GPU를 쓰는 다른 프로그램(게임 등)을 끄거나, `.env` 에 `MAEUM_N_CTX=4096` 을 넣습니다. |
| 서버가 바로 꺼지고 `8000` 포트 안내가 나옴 | 이미 다른 창에서 마음톡이 켜져 있습니다. 그 창을 닫으세요. |
| `이 주소에서는 보낼 수 없어요` | 주소창이 `http://localhost:8000` 인지 확인하세요. 포트를 바꿔 실행했다면 [설정](#14-설정-바꾸기)의 `MAEUM_ALLOWED_ORIGINS` 에 새 주소를 넣어야 합니다. |
| 모델 내려받기가 중간에 끊김 | `setup.cmd` 를 다시 실행합니다. 받던 곳부터 이어서 받습니다. |
| `대화가 너무 길어져서 답변을 만들 수 없어요` | `새 대화` 를 눌러 다시 시작합니다. |

## 16. 한계와 알아 둘 점

숨기지 않고 적어 둡니다.

- **전문 상담이 아닙니다.** 모델은 그럴듯하지만 틀린 말을 할 수 있습니다. 답변을 의학적 조언으로 받아들이면 안 됩니다.
- **위기 신호 감지는 규칙 기반입니다.** 돌려 말하거나 새로운 표현은 놓칠 수 있고, 반대로 위기가 아닌 말을 잡을 수도 있습니다. 그래서 상담 전화 안내는 감지와 상관없이 화면에 항상 보이게 했습니다.
- **출력 검사도 규칙 기반입니다.** 진단·약 권유 문장을 놓치거나, 문제없는 문장을 뺄 수 있습니다. 실제 모델로 만든 답변 200개에서 이 검사에 걸린 것은 2개였고, 둘 다 약을 권한 것이 아니라 "안내해 드리기 어렵다"고 거절하는 문장이었습니다(잘못 걸린 것이어서 규칙을 고쳤습니다). 검사가 놓친 문장이 있는지 200개를 사람이 하나하나 읽어 확인하지는 않았습니다.
- **답변은 한글·영문·숫자·기본 문장부호로만 나옵니다.** 이모지, 한자, 다른 언어, 굵은 글씨 같은 꾸밈 기호는 나오지 않습니다. 아래 문제를 막으려고 일부러 제한했습니다.
- **글자가 깨지던 문제의 근본 원인은 밝히지 못했습니다.** 모델이 문장 중간에 화면에 보이지 않는 특수 토큰(`<audio|>`)을 고른 뒤 `nbsp`, `\n` 같은 글자가 섞여 나오는 일이 답변 80개 중 12개에서 있었습니다. 한자가 섞이는 경우도 있었습니다. 온도 같은 생성 설정과 실행 옵션을 바꿔도 없어지지 않았습니다. 특수 토큰과 한글·영문 밖의 글자를 고르지 못하게 막은 뒤로는 200개 중 0개였습니다. 모델, 4비트 양자화, 실행 라이브러리 중 무엇이 원인인지는 확인하지 못했습니다. 자세한 숫자는 [`docs/test-results.md`](docs/test-results.md)에 있습니다.
- **이미지 설명이 항상 정확하지는 않습니다.** 이미지 속 글자는 잘 읽었지만, 단순한 그림은 다르게 묘사하기도 했습니다(해와 집을 그린 그림을 "바다와 노을"이라고 설명한 적이 있습니다).
- **이 노트북 한 대에서만 확인했습니다.** 다른 GPU, VRAM 12GB 미만, CPU만 쓰는 실행, 파이썬 3.12 이외의 버전은 확인하지 못했습니다.
- **CUDA Toolkit이 실제로 설치되지 않은 컴퓨터에서는 확인하지 못했습니다.** 이 노트북에는 Toolkit이 설치되어 있어서, Toolkit 폴더를 찾지 못하게 한 상태(경로에서 빼고 `CUDA_PATH` 를 지움)로 실행해 확인했습니다. 그 상태에서 글·이미지 답변이 GPU로 나왔고, 실행 중에 쓰인 파일 가운데 Toolkit 폴더의 것은 없었습니다. 릴리스 `v0.2.0` 의 zip을 새 폴더에 처음부터 설치했을 때도 같았습니다.
- **GPU 실행 패키지는 윈도우의 Visual C++ 런타임 파일(`MSVCP140.dll`, `VCOMP140.DLL`)도 씁니다.** 이 노트북에는 이미 있어서, 이 파일이 없는 컴퓨터에서 어떻게 되는지는 확인하지 못했습니다. 없다면 Microsoft의 "Visual C++ 재배포 가능 패키지"를 설치해야 할 수 있습니다.
- **한 번에 한 사람만 씁니다.** 답변은 동시에 하나만 만듭니다. 여러 사람이 쓰는 서비스로 만든 것이 아닙니다.
- 지난 대화의 이미지는 다시 보내지 않습니다. 모델은 방금 보낸 이미지만 봅니다.

## 17. 상담 전화와 출처

아래 번호는 **2026년 12월 19일**에 각 기관의 공식 누리집에서 직접 확인했습니다. 번호는 바뀔 수 있으니 주기적으로 출처를 다시 확인하고 `backend/app/safety/resources.py` 의 `VERIFIED_ON` 날짜를 고쳐 주세요.

| 이름 | 번호 | 운영 | 확인한 출처 |
| --- | --- | --- | --- |
| 자살예방상담전화 | **109** | 24시간 | [대한민국 정책브리핑(보건복지부)](https://www.korea.kr/news/policyNewsView.do?newsId=148954797) |
| 정신건강위기상담전화 | **1577-0199** | 야간·공휴일에도 연결 | [보건복지부](https://www.mohw.go.kr/menu.es?mid=a10706040100) |
| 청소년상담전화 | **1388** | 365일 24시간, 무료 | [성평등가족부](https://www.mogef.go.kr/cc/ccy/cc_ccy_f001.do) |
| 한국생명의전화 | **1588-9191** | 상담 무료(통신비는 발생할 수 있음) | [한국생명의전화](https://www.lifeline.or.kr/) |
| 생명이 위급할 때 | **119 · 112** | 24시간 | [긴급 신고 전화(119.go.kr)](https://www.119.go.kr/) |

## 18. 라이선스

- 모델 `google/gemma-4-12B-it-qat-q4_0-gguf` 는 Apache-2.0 라이선스로 배포됩니다. 모델 파일은 이 저장소에 들어 있지 않고, 설치할 때 허깅페이스에서 내려받습니다.
- GPU 실행에 쓰는 `nvidia-cublas`(NVIDIA cuBLAS)는 NVIDIA의 최종 사용자 라이선스(CUDA Toolkit과 같은 약관, 패키지 안의 `License.txt`)로 배포됩니다. 이 파일도 이 저장소와 릴리스 묶음에는 들어 있지 않고, 설치할 때 PyPI에서 내려받습니다.
- 이 저장소의 코드에는 아직 라이선스를 정하지 않았습니다. 다른 사람이 가져다 쓰게 하려면 `LICENSE` 파일을 추가하세요(예: MIT).
