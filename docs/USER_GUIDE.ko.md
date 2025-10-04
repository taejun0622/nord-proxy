# Nord Proxy 사용자 가이드 (자세한 설명서)

NordVPN 기반의 동적 HTTP 프록시 플랫폼입니다. 컨트롤러(FASTAPI)와 HAProxy, 그리고 런타임에 생성되는 gluetun 워커 컨테이너로 구성되며, 국가별로 프록시 트래픽을 라우팅하고 워커를 동적으로 스케일/이동/재시작할 수 있습니다.

이 문서는 설치부터 운영, API, 라우팅 규칙, 보안, 문제 해결까지 자세히 안내합니다.

---

## 1) 개요와 아키텍처

- 구성 요소:
  - `controller`(FastAPI, 8000): 도커를 제어해 워커를 생성/삭제/이동/재시작하고, HAProxy 설정을 템플릿으로 렌더링 후 무중단 리로드합니다.
  - `haproxy`(8080): HTTP 프록시 진입점. 헤더/사용자명 기반 라우팅을 수행합니다.
  - `gluetun` 워커들: NordVPN에 연결된 프록시(HTTP proxy) 컨테이너.
- 데이터 흐름:
  - 클라이언트는 `http://<user>:<pass>@<haproxy_host>:8080` 형태로 접속합니다.
  - `user`가 국가 코드(`us`, `fr`, …)이거나 사전 매핑된 사용자명일 경우 해당 국가 백엔드로 라우팅됩니다.
  - 컨트롤러 API(8000)로 워커 수를 조절/이동/재시작하면, HAProxy 구성이 재생성되고 graceful reload 됩니다.

아키텍처(요약)
```
[Client] → [HAProxy:8080] → [gluetun Workers]
              ↑
         [Controller:8000] → [Docker Engine]
```

---

## 2) 요구 사항

- Docker 및 Docker Compose (Docker Desktop 또는 Linux + Docker)
- NordVPN 서비스 자격증명 (일반 로그인 계정이 아닌 서비스용 자격)
- Linux 환경 권장 (gluetun은 `/dev/net/tun` 디바이스 및 `NET_ADMIN` 권한 필요)
  - Docker Desktop(맥/윈도우)에서도 동작할 수 있으나, 저수준 네트워크/디바이스 제약으로 제약이 있을 수 있습니다.

---

## 3) 설치 및 실행

1) 환경 변수 파일 준비
- 템플릿 복사 후 값 채우기
```
cp .env.example .env
```
- `.env`에서 반드시 설정해야 하는 값
  - `NORD_USER`: NordVPN 서비스 사용자명
  - `NORD_PASS`: NordVPN 서비스 비밀번호
- 보안 권장
  - `API_KEY`: 컨트롤러 보호용 API 키 (임의의 안전한 문자열)
  - `TZ`: 기본 `Asia/Seoul`, 필요 시 변경

2) 서비스 기동
```
docker-compose up -d
```
- 컨테이너
  - `controller`: 8000 포트 공개
  - `haproxy`: 8080 포트 공개
- 네트워크/볼륨
  - `nord-proxy-net` 네트워크 자동 생성
  - `haproxy-config` 볼륨에 `/etc/haproxy/haproxy.cfg` 저장
  - `state/state.json`에 워커/사용자 매핑 상태 저장

3) 정상 동작 확인
```
curl http://localhost:8000/healthz
# → {"ok": true}
```

컨트롤러 API를 보호하려면 다음과 같이 헤더를 포함하세요.
```
-H "X-API-Key: <당신의_API_KEY>"
```

---

## 4) 기본 사용 시나리오

1) 국가별 워커 생성/스케일링
```
# 미국 워커 2개 생성
curl -X POST http://localhost:8000/scale \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: <API_KEY>' \
  -d '{"cc":"us","replicas":2}'

# 프랑스 워커 1개 생성
curl -X POST http://localhost:8000/scale \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: <API_KEY>' \
  -d '{"cc":"fr","replicas":1}'
```

2) 프록시 사용 (국가 코드 기반)
```
# 미국 프록시로 외부 IP 확인
curl -x http://us:any@localhost:8080 http://ifconfig.io

# 프랑스 프록시로 외부 IP 확인
curl -x http://fr:any@localhost:8080 http://ifconfig.io
```
- 핵심: HAProxy는 HTTP Proxy의 `Proxy-Authorization` 헤더(= `http://<user>:<pass>@...`의 `<user>` 부분)를 검사하여 백엔드를 선택합니다.
  - `<user>`가 국가 코드면 해당 `backend_<cc>`로 라우팅.
  - `<user>`가 사용자 매핑에 존재하면 해당 국가로 라우팅.
  - 그 외에는 기본 백엔드(모든 워커 라운드로빈)로 라우팅.

3) IP 회전 (워커 재시작)
```
curl -X POST http://localhost:8000/rotate \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: <API_KEY>' \
  -d '{"name":"gluetun-us-1"}'
```

4) 국가 이동 (워커 재생성)
```
curl -X POST http://localhost:8000/move \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: <API_KEY>' \
  -d '{"name":"gluetun-us-1","cc":"jp"}'
```

5) 사용자명 → 국가 매핑
```
# "us-rotate"라는 사용자명을 미국으로 고정
curl -X POST http://localhost:8000/map-user \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: <API_KEY>' \
  -d '{"user":"us-rotate","cc":"us"}'

# 사용
curl -x http://us-rotate:any@localhost:8080 http://ifconfig.io
```

6) 상태 확인/워커 삭제
```
curl -H 'X-API-Key: <API_KEY>' http://localhost:8000/status
curl -X DELETE -H 'X-API-Key: <API_KEY>' \
  "http://localhost:8000/worker?name=gluetun-us-1"
```

---

## 5) 지원 국가 코드(기본)

`us`, `fr`, `jp`, `de`, `uk`, `ca`, `au`, `kr`, `nl`, `se`

컨트롤러는 gluetun의 `SERVER_COUNTRIES`에 국가 이름을 넘깁니다. 필요 시 `controller/docker_manager.py`의 `country_map`을 확장하세요.

---

## 6) 컨테이너/네트워크 상세

- 워커 네이밍: `gluetun-<cc>-<index>` 형식 (예: `gluetun-us-1`)
- 워커 환경 변수(일부):
  - `VPN_SERVICE_PROVIDER=nordvpn`
  - `OPENVPN_USER`/`OPENVPN_PASSWORD`: Nord 자격증명
  - `SERVER_COUNTRIES`: 국가 이름
  - `HTTPPROXY=on`, `HTTPPROXY_LISTENING_ADDRESS=":8888"`
- HAProxy 템플릿: `haproxy/haproxy.tpl.cfg`
  - `user_map`(사용자명 → cc) 및 직접 cc 매칭 ACL 생성
  - 모든 워커 백엔드(`backend_default`)도 제공
- 상태 저장: `state/state.json`
  - `workers`: 현재 활성 워커 목록(name/cc/ip/port)
  - `user_map`: 사용자명 → cc 매핑 테이블

---

## 7) API 레퍼런스(요약)

공통: 모든 변경/조회 API는 권장적으로 `-H "X-API-Key: <API_KEY>"`를 포함하세요.

- `GET /healthz`
  - 헬스 체크. `{ "ok": true }`
- `GET /status`
  - 현재 워커, 사용자 매핑, 요약 카운트 반환.
- `POST /scale`
  - 바디: `{ "cc": "us", "replicas": 3 }`
  - 해당 국가 워커 수를 정확히 `replicas`로 맞춤(스케일 업/다운).
- `POST /rotate`
  - 바디: `{ "name": "gluetun-us-1" }`
  - 해당 워커 재시작(IP 변경 유도).
- `POST /move`
  - 바디: `{ "name": "gluetun-us-1", "cc": "jp" }`
  - 워커를 제거 후 같은 이름으로 새 국가로 재생성.
- `POST /map-user`
  - 바디: `{ "user": "us-rotate", "cc": "us" }`
  - 사용자명 라우팅 매핑 추가/갱신.
- `DELETE /worker?name=<worker_name>`
  - 특정 워커 제거.
- `POST /reload`
  - HAProxy 설정 재렌더링 및 graceful reload.

오류 형식(예시):
```
{
  "ok": false,
  "error": { "code": "WORKER_NOT_FOUND", "message": "..." }
}
```

---

## 8) 클라이언트 예시(프록시 사용)

- curl
```
# us 백엔드로 라우팅
curl -x http://us:any@<host>:8080 https://httpbin.org/ip

# 사용자 매핑된 아이디로 라우팅
curl -x http://us-rotate:any@<host>:8080 https://httpbin.org/ip
```

- Node.js (axios)
```js
const axios = require('axios');
const HttpsProxyAgent = require('https-proxy-agent');

const agent = new HttpsProxyAgent('http://us:any@<host>:8080');
axios.get('https://httpbin.org/ip', { httpsAgent: agent, proxy: false })
  .then(res => console.log(res.data))
  .catch(console.error);
```

- Python (requests)
```py
import requests
proxies = {
  'http': 'http://us:any@<host>:8080',
  'https': 'http://us:any@<host>:8080'
}
print(requests.get('https://httpbin.org/ip', proxies=proxies, timeout=20).text)
```

---

## 9) 운영 팁 및 보안

- API 보호: `API_KEY` 설정 후 컨트롤러 호출 시 `X-API-Key` 헤더 사용.
- 프록시 포트(8080)는 신뢰 네트워크 내부로 제한하세요.
- NordVPN 정책 준수: 과도한 연결/회전은 제한될 수 있습니다.
- 리로드: 컨트롤러가 설정 렌더링 후 `SIGUSR2`로 HAProxy graceful reload 수행.
- 리소스 계획: 국가별 워커 수는 계정 한도/호스트 리소스 범위 내로 운영하세요.

---

## 10) 문제 해결(트러블슈팅)

- `NORD_USER/NORD_PASS is required` 오류
  - `.env`에 정확한 서비스 자격증명 입력, 재기동.
- 워커 IP가 `status`에 나타나지 않음
  - 워커 생성 직후 1~3초 지연이 있을 수 있음.
  - 도커 네트워크 `nord-proxy-net`이 존재하는지 확인.
- 프록시 접속 실패(연결 거부/시간초과)
  - `haproxy`가 8080에서 수신 중인지 `docker ps`, `docker logs haproxy`로 확인.
  - 워커가 최소 1개 이상이어야 함. `POST /scale`로 생성.
- 컨트롤러 API 403
  - `X-API-Key` 헤더와 `.env`의 `API_KEY`가 일치하는지 확인.
- Docker Desktop 환경에서 gluetun 실패
  - `/dev/net/tun`/`NET_ADMIN` 제약이 있을 수 있음. Linux 호스트에서 검증 권장.

---

## 11) 커스텀/확장 포인트

- 국가 코드 확장: `controller/docker_manager.py`의 `country_map` 수정
- 기본 포트 변경: `.env`에서 `HTTPPROXY_PORT`(워커 내부) 조정 가능
- HAProxy 라우팅 규칙 커스터마이즈: `haproxy/haproxy.tpl.cfg` 템플릿 수정

---

## 12) 라이선스/유의사항

- 내부/자사 용도로만 사용하고, NordVPN 서비스 약관을 준수하세요.
- 공개 환경에 노출 시, 보안(인증/접근제어/로그 관리)을 강화하세요.

