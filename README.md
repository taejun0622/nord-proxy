# Nord Proxy

NordVPN 기반의 동적 HTTP 프록시 플랫폼. 컨테이너를 런타임에 생성/삭제/이동/재시작하여 IP를 동적으로 관리합니다.

## 특징

- **단일 진입 포트**: 8080 (HTTP 프록시)
- **동적 제어 API**: FastAPI 컨트롤러 (8000 포트)
- **무중단 리로드**: HAProxy graceful reload
- **국가별 라우팅**: Proxy-Authorization 헤더로 국가 선택
- **IP 회전**: 워커 재시작으로 IP 변경
- **사용자 매핑**: 사용자 정의 username → 국가 매핑

## 빠른 시작

### 1. 환경 설정

```bash
cp .env.example .env
# .env 파일을 편집하여 NordVPN 자격증명 입력
```

### 2. 서비스 시작

```bash
docker-compose up -d
```

### 2.5. API 보안 (권장)

컨트롤러 API를 보호하려면 `.env`에 `API_KEY`를 설정하고, 모든 API 호출에 `X-API-Key` 헤더를 포함하세요.

예시:
```
curl -H "X-API-Key: <API_KEY>" http://localhost:8000/status
```

### 3. 워커 생성

```bash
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

### 4. 프록시 사용

```bash
# 미국 프록시 사용
curl -x http://us:any@localhost:8080 http://ifconfig.io

# 프랑스 프록시 사용
curl -x http://fr:any@localhost:8080 http://ifconfig.io
```

## API 엔드포인트

### 상태 조회
```bash
curl -H "X-API-Key: <API_KEY>" http://localhost:8000/status
```

### 워커 스케일링
```bash
curl -X POST http://localhost:8000/scale \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: <API_KEY>' \
  -d '{"cc":"us","replicas":3}'
```

### IP 회전
```bash
curl -X POST http://localhost:8000/rotate \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: <API_KEY>' \
  -d '{"name":"gluetun-us-1"}'
```

### 국가 이동
```bash
curl -X POST http://localhost:8000/move \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: <API_KEY>' \
  -d '{"name":"gluetun-us-1","cc":"jp"}'
```

### 사용자 매핑
```bash
curl -X POST http://localhost:8000/map-user \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: <API_KEY>' \
  -d '{"user":"us-rotate","cc":"us"}'
```

### 워커 삭제
```bash
curl -X DELETE -H "X-API-Key: <API_KEY>" "http://localhost:8000/worker?name=gluetun-us-1"
```

## 자세한 가이드

더 자세한 설치/운영/문제 해결 가이드는 `docs/USER_GUIDE.ko.md`를 참고하세요.

## 지원 국가 코드

- `us` - United States
- `fr` - France
- `jp` - Japan
- `de` - Germany
- `uk` - United Kingdom
- `ca` - Canada
- `au` - Australia
- `kr` - South Korea
- `nl` - Netherlands
- `se` - Sweden

## 아키텍처

```
[Client] → [HAProxy:8080] → [gluetun Workers]
              ↑
         [Controller:8000] → [Docker Engine]
```

## 보안

- API_KEY를 설정하여 Controller API 보호
- 프록시 포트(8080)는 신뢰 네트워크에만 노출
- Docker 소켓 마운트에 주의

## 라이선스

이 프로젝트는 내부/자사 용도로만 사용하세요. NordVPN 서비스 약관을 준수하세요.
