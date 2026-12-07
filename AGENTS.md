# comic-maker 작업 안내

- 이 프로젝트는 https://github.com/Hwangyuseong/comic-maker 를 기반으로 한 독립 만화 제작기다.
- 사용자는 2026-11-10 기존 영상ai 만화 탭과 분리해서 새 프로젝트로 진행하기로 했다.
- 현재 상태와 검증 범위는 PROJECT_STATUS.txt를 먼저 읽는다.
- 확인한 사실, 추정, 미검증 사항을 구분하고 사용자의 제안을 코드와 기록으로 검토한다.
- 프로젝트 경로는 C:\AI\comic-maker를 유지한다. 한글 경로에서 OpenCV 입출력 실패를 재현했다.
- Python은 .venv\Scripts\python.exe를 사용한다. 실행 진입점은 만화작업실.cmd이다 (그림 엔진 켜기·검수 AI 확인·작업실 켜기를 한 번에; 확인 도구 nk_launch.py). nk.bat은 .venv를 먼저 쓴다.
- 기존 영상ai 프로젝트, 생성물, 공유 ComfyUI 설정은 별도 요청 없이 변경하지 않는다.
- upstream 기능을 먼저 재사용하며 로컬 연결 코드는 분리한다. 
- GPU 테스트 전 공유 ComfyUI/Ollama의 다른 작업 유무를 확인한다. 이 앱의 일시정지 기능도 공유 모델을 내릴 수 있다.
- 테스트 통과와 실제 그림 품질 승인을 구분한다. 필수 Anima 모델 설치와 ComfyUI 인식 검증은 완료됐고, 실물 생성 품질은 아직 미검증이다.
- 기존 기본 검사: .venv\Scripts\python.exe -X utf8 -m pytest tests/unit -q
- 모의 전체 흐름: .venv\Scripts\python.exe -X utf8 tests/run_selftest.py
- 2026-11-10 사용자 지시: AI 모델 교체는 먼저 이유와 비교 근거를 설명하고 사용자에게 확인받는다. '우리 세팅에 맞추자'만으로 모델 교체 승인을 추정하지 않는다. 모델 크기만으로 품질 우열을 단정하지 않는다.
- 만화 작품을 만드는 일(설정·인물·글콘티 작성, 검사, 그리기)을 맡았으면 에이전트로_만화_만들기.md를 따른다. 사람이 채팅 AI로 할 때의 흐름은 채팅AI로_만화_만들기.md, 작업실 안에서는 「📖 연재 도우미」(nk_series.py, assistant_ui/series-helper.*).
