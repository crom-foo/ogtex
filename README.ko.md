# OGTEX — Open Game Texture

<p align="center"><img src="assets/ogtex-mark.png" alt="OGTEX 심볼 마크" width="180"></p>

<p align="center">
  <a href="https://github.com/crom-foo/ogtex/releases/tag/viewer-v0.1.0"><img src="website/assets/download-badge.svg" alt="Download OGTEX Viewer 0.1.0" width="286"></a>
</p>
<p align="center">Windows Portable · Viewer 0.1.0 · <a href="https://crom-foo.github.io/ogtex/">프로젝트 웹사이트</a></p>
<p align="center">OG14 · PNG · JPEG · WebP · GIF · BMP<br>확대 · 채널 확인 · 픽셀 비교 · 폴더 탐색</p>
<p align="center"><img src="website/assets/viewer-preview.png" alt="Cracked Concrete 노멀 맵을 표시한 OGTEX Viewer 미리보기" width="850"></p>
<p align="center">뷰어 화면 미리보기 · 텍스처: <a href="https://polyhaven.com/a/cracked_concrete">Cracked Concrete</a>, Dimitrios Savva, Poly Haven, CC0</p>

**정수형 게임 텍스처의 무손실 압축과 빠른 복원을 연구하는 프로토타입입니다.**

> Smaller. Faster. Lossless. — 모든 이미지와 컴퓨터에서 보장되는 성능이 아니라 프로젝트 목표입니다.

[English](README.md)

## OGTEX 소개

OGTEX는 UINT8·UINT16 정수 샘플로 구성된 게임 텍스처를 더 작게 저장하고,
빠르고 정확하게 복원하는 방법을 연구합니다. 현재 연구 범위는 채널 수
1~4인 정수 이미지입니다. EXR 같은 부동소수점 포맷은 목표 범위에 포함하지
않습니다.

핵심 원칙은 픽셀 값의 정확한 보존입니다. 인코더와 디코더는 감마·색 공간
변환, 노멀 정규화, 채널 재해석 또는 그 밖의 픽셀 보정을 암묵적으로
적용하지 않아야 합니다.

## 현재 상태

**Research Prototype.** 이 저장소는 Python/NumPy 기반 v1.7 Format Tester와
실험용 OG14 컨테이너를 포함합니다. OG14는 확정되거나 안정된 교환용 규격이
아닙니다. 뷰어에는 지원하는 연구용 변환을 위한 Rust 디코더가 포함됩니다.
더 넓은 파일 호환성과 손상 처리 검증은 향후 과제입니다.

현재 벤치마크는 여섯 가지 무손실 변환, 독립 가로 Stripe, 병렬 디코딩을
실험합니다. 코덱 자동 선택은 연구 중이며, 측정 결과는 테스트를 실행한
컴퓨터에 따라 달라집니다.

## 최신 제공 데이터 테스트

v1.7 테스터로 PNG 텍스처 13개를 검사하고 PNG Level 6을 비교 기준으로
사용했습니다. OGTEX 벤치마크 결과 321개가 모두 비트 단위 복원 검증을
통과했습니다. 테스트 컴퓨터에서는 각 이미지마다 PNG Level 6보다 크지 않은
8스레드 OGTEX 후보를 찾았고, 해당 후보들은 PNG보다 1.3~29.1% 작고 약
2.4~10.9배 빠르게 디코딩됐습니다.

이 수치는 해당 프로토타입, 컴퓨터, PNG 픽셀 배열에 대한 측정입니다. 다른
하드웨어의 결과나 게임 전체 로딩 시간을 뜻하지 않습니다. 제공된 텍스처
파일은 이 저장소에서 제외합니다. 결과 CSV에는 파일명과 해시가 기록되며
이미지 데이터는 포함하지 않습니다.

실험한 Normal-Z 예측식은 두 노멀 맵을 정확히 복원했지만, 파일이 약 22% 더
커지고 디코딩도 느려졌습니다. 기본 코덱 후보에는 포함하지 않았습니다.
현재 설계에서 Normal 프로필은 픽셀 계산이 아닌 설명용 메타데이터입니다.

[전체 결과 보고서](RESULTS-v1.7.md),
[13개 이미지 CSV](ogtex-v17-all-assets.csv),
[포맷 계산식 초안](docs/OGTEX-Format-Math-Draft.md)을 참고하세요.

## OGTEX Viewer

실험용 [Tauri 뷰어](viewer/README.md)는 일반 이미지와 연구용 OG14 파일을
열고 확대, 채널 확인, 픽셀 값 확인, 비트 단위 비교를 제공합니다. Windows에서
실행하고 빌드하는 방법은 뷰어 안내에 정리했습니다.
Windows Portable 빌드는 [Releases](https://github.com/crom-foo/ogtex/releases)에서
받을 수 있습니다. [샘플 출처](viewer/samples/README.md)에서 원본과 라이선스를 확인하세요.

## 벤치마크 실행

Python 3.9, NumPy, OpenCV 환경에서 확인했습니다.

```powershell
python -m pip install numpy opencv-python
python run_v17.py "path\to\texture.png" --out results.csv
```

테스터는 1~4채널 UINT8/UINT16 PNG를 받습니다. 전체 옵션은
`python run_v17.py --help`로 확인할 수 있습니다. CSV에는 원본과 디코딩 픽셀의
SHA-256, 이미지 정보, 저장 크기, 시간 측정값, 비트 일치 결과가 기록됩니다.

경계값 회귀 검사는 다음 명령으로 실행합니다.

```powershell
python test_boundaries_v17.py
```

Gray+Alpha PNG 픽스처 파일은 저장소에 넣지 않았습니다. 필요하면
`python make_gray_alpha_fixtures.py`로 로컬에서 만들고 벤치마크에 전달하세요.

## 개발 원칙

- UINT8·UINT16 샘플을 무손실 모드에서 정확히 보존합니다.
- 텍스처의 의미는 메타데이터로 표현하고, 픽셀 값은 임의로 바꾸지 않습니다.
- 작은 압축률 향상보다 단순하고 빠른 디코딩을 우선합니다.
- 일반 사용자가 코덱 설정을 직접 고르지 않도록 합니다.
- 성능 수치에는 측정 조건과 한계를 함께 공개합니다.
- 파일 규격과 디코더를 검토할 수 있도록 공개합니다.

## 라이선스

이 프로젝트는 MIT 라이선스로 공개합니다. 자세한 내용은 [LICENSE](LICENSE)를
참고하세요.
