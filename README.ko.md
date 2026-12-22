# Heating Controller

[English](README.md) | 한국어 

> 초기 프리릴리즈: 실제 HA 환경에서의 전체 동작과 HACS 설치 검증은 진행 중입니다.

Home Assistant 기존 난방 전용 Climate 엔티티 위에 주기 난방과 종료 타이머를 추가하는 독립적인 통합입니다. COMMAX Cloud, EW11, 보일러 프로토콜을 직접 호출하지 않고 HA 표준 Climate 서비스만 사용합니다. MQTT 및 별도 데몬은 필요하지 않습니다.

**지원 범위:** Home Assistant Core 2026.12 이상을 대상으로 개발했습니다. 기존 Heat/Off 전용 Climate 엔티티가 필요합니다. 초기 버전의 등록과 주기 난방 시작은 COMMAX IoT 환경에서 확인했지만, 최신 버전의 전체 현장 검증과 다른 통합의 호환성은 아직 확인되지 않았습니다.

## 설치 전에

- HA 백업을 만들어 두세요.
- 원본 난방 통합은 유지합니다. 가상 제어기가 없더라도 기존 월패드/온도조절기와 기존 제조사 앱은 계속 사용할 수 있습니다.
- 첫 테스트는 사용자가 곁에서 확인 가능한 한 방(예: 침실)으로 한정합니다. 정상적인 원래 온도조절기 안전 설정을 유지하며 실제 온수 공급 여부와 각 상태를 직접 확인하세요.
- 이 통합은 난방 기기의 안전 제어나 과열 방지를 대체하지 않습니다. HA/인터넷/클라우드 또는 장치 장애가 지속되면 끄기 명령도 전달할 수 없습니다. HA를 중단하거나 통합을 제거하기 전 난방을 직접 끄고 확인하세요.

## 수동 설치 (HA OS)

1. ZIP 압축을 풀면 `custom_components/heating_controller/`가 있습니다.
2. Samba share 또는 Terminal & SSH 등 이미 승인된 파일 접근 방법으로 이 폴더 전체를 HA 설정 디렉터리의 `custom_components/` 밑에 복사합니다. 기준은 `configuration.yaml`이 존재하는 디렉터리입니다. HA Core 관점의 경로는 `/config/custom_components/heating_controller/manifest.json`입니다. Samba/앱이 보는 경로는 환경에 따라 다를 수 있습니다.
3. HA Core를 재시작합니다. Docker 컨테이너를 직접 수정하거나 새 이미지를 만들 필요가 없습니다.
4. 설정 → 기기 및 서비스 → 헬퍼(Helpers) → 헬퍼 만들기(Create helper) → **Heating Controller** 검색.
5. 제어기 이름, 원본 난방 Climate, 시작 희망 온도를 입력합니다. 전용 Heat/Off 및 target temperature 지원 엔티티만 허용됩니다. 최초 등록 시에는 어떤 명령도 보내지 않습니다.
6. 생성된 가상 장치의 엔티티를 대시보드에 추가합니다. 나머지 방도 헬퍼 만들기로 하나씩 등록할 수 있습니다.
7. 문제가 없다면 외부 음성 제어에는 새 가상 Climate만 노출하고 원본도 계속 활성화해 둡니다(숨김은 가능하나 비활성화하면 안 됩니다).

## v0.2.1 업데이트 — 전용 카드 자동 등록과 Google Home 선택형 제어

기존 헬퍼를 삭제하지 말고 업데이트 후 HA Core를 재시작하세요. 전용 카드를 사용하지 않아도 기존 엔티티는 정상적으로 사용할 수 있습니다.

### 전용 대시보드 카드 등록

1. 가상 난방 헬퍼가 하나 이상 등록되어 정상적으로 로드된 상태인지 확인하세요.
2. 브라우저를 새로고침하거나 HA 앱을 다시 열어 주세요. 통합이 설치 버전에 맞춰 JavaScript 모듈을 자동 등록합니다. 일반적인 설치에서는 리소스를 수동으로 추가하거나 버전을 수정할 필요가 없습니다.
3. 대시보드 편집 → 카드 추가 → Heating Controller를 선택합니다. YAML로도 추가할 수 있습니다.

```yaml
type: custom:heating-controller-card
entity: climate.YOUR_VIRTUAL_ENTITY
```

4. 원본 COMMAX가 아닌 가상 난방 Climate를 선택합니다. 연결된 주기·난방 시간·타이머·상태 엔티티는 자동 검색합니다.

**v0.2.0에서 업데이트하는 경우:** UI에서 등록한 동일한 상대 경로의 카드 모듈 리소스만 자동 등록 후 정리합니다. 기존 대시보드 카드와 다른 리소스는 수정하지 않습니다. 리소스 목록에 Heating Controller 카드 URL이 더 이상 보이지 않아도 정상입니다. 이전에 절대 URL로 등록했다면 새 카드의 동작을 확인한 후 해당 항목을 직접 제거하세요. YAML로 리소스를 관리하는 경우에는 기존 카드 URL을 YAML에서 제거하고 재시작해야 자동 버전 갱신을 사용할 수 있습니다. YAML 파일은 자동 변경하지 않습니다. v0.2.0으로 되돌리면 `/heating_controller/frontend/heating-controller-card.js?v=0.2.0`을 JavaScript module로 다시 등록하세요.

현재/목표 온도, 일반·주기난방 전환, 주기와 난방 시간, 단계 전환까지 남은 시간, 종료 타이머와 예정 시각을 한 카드에서 확인합니다. 카드에 표시하는 상태는 실제 밸브 개방의 증거가 아닙니다.

### Google Home 연동 (선택)

HA와 Google Home 연동이 이미 설정되어 있어야 합니다. 기본 Climate로는 온도와 켜기/끄기, Switch로는 종료 타이머를 제어할 수 있습니다. 주기 설정을 위해 추가된 다음 Select 엔티티는 기본적으로 비활성화되어 있습니다.

- Heating mode options: 일반 / 주기난방
- Cycle period options: 반복 주기 선택
- Heating time options: 난방 허용 시간 선택
- Timer duration options: 종료 타이머 시간 선택

필요한 Select를 가상 난방 장치의 엔티티 목록에서 활성화하고, HA 음성 비서 노출 설정에서 가상 Climate, 종료 타이머 Switch 및 필요한 Select만 노출하세요. 원본 난방은 비활성화하지 말고 중복 노출만 피합니다. Google Home 기기를 동기화하세요. 선택지는 정해진 값 중에서 선택하며, 사용 가능한 선택지가 바뀌면 재동기화가 필요할 수 있습니다. 시간 선택은 다음 타이머의 설정이며, 실제 타이머는 스위치를 켜야 시작됩니다. 이미 시작한 타이머 종료 시각은 바뀌지 않습니다.

Google Home의 실제 앱 표시, 한국어 음성 인식 및 기기 동기화는 아직 현장 검증 전입니다. 별도 Google 인증이나 외부 서버는 추가하지 않았습니다.

## v0.1.5 업데이트 — 안정성과 사용성

- 종료 타이머 만료 시점의 취소 경쟁 조건을 수정했습니다. 만료된 타이머를 취소하는 요청은 종료를 취소하지 않습니다.
- 영어/한국어 엔티티 명칭과 난방 단계·제어 상태 표시를 제공합니다. 내부 상태 코드와 기존 엔티티 ID, 사용자가 지정한 이름은 유지됩니다.
- 종료 예정 시각 센서를 추가합니다(타이머가 없으면 알 수 없음). 제어기 상태는 진단 항목에 분류합니다. 난방 정지 버튼은 원본 연결 불가 상황에서도 정지 의도를 기록할 수 있으므로 유지합니다.
- COMMAX 환경에서 주기난방 중 타이머를 켜도 기존 주기를 유지하고 휴지 단계로 전환되는 것을 확인했습니다. 최종 종료 및 실제 밸브 작동은 현장 검증이 필요합니다.

## v0.1.3 업데이트 — 운전 상태 아이콘

v0.1.2의 난방 로직, 기존 엔티티 ID, 저장된 설정을 유지하고, 가상 Climate의 `entity_picture`를 상태에 따라 변경합니다. 통합/장치 목록의 정적 브랜드 로고는 그대로입니다.

| 상태 | 열기 | 바닥 | 반복 화살표 |
|---|---|---|---|
| 정지 | 회색 | 회색 | 없음 |
| 일반 난방 (원본 Heat) | 주황색 | 주황색 | 없음 |
| 주기 난방 (원본 Heat) | 주황색 | 주황색 | 주황색 |
| 주기 난방 (원본 Off) | 회색 | 주황색 | 주황색 |

색상은 원본 HA Climate가 보고한 Heat/Off를 사용합니다. 전환 명령에 지연이 있으면 관측 상태가 바뀔 때까지 기존 색상을 유지하며, 실제 밸브 또는 바닥 온도를 측정하는 것은 아닙니다. 종료 타이머는 계속 별도 스위치/센서에서 표시하며, 종료 타이머만으로 반복 화살표가 나타나지는 않습니다. 원본이 unavailable이면 기본 UI의 사용 불가 표시로 돌아갑니다.

업데이트 전 가상 난방을 정지하고 원본 OFF를 확인합니다. 기존 폴더에 덮어쓴 뒤 HA Core를 재시작하세요. 새 헬퍼 등록, HACS 프런트엔드 플러그인, 외부 URL은 필요하지 않습니다. 통합이 HA의 HTTP API를 이용해 네 개의 정적 PNG만 제공합니다.

기기 페이지 또는 기본 카드가 엔티티 이미지를 표시하는지는 프런트엔드 컴포넌트에 따라 다릅니다. 대시보드에서 확실히 사용하려면 기본 Tile 카드를 편집하고 **Show entity picture**를 활성화하거나 아래 YAML을 이용하세요. `climate.YOUR_VIRTUAL_ENTITY`는 원본 COMMAX가 아닌 실제 가상 Climate 엔티티 ID로 바꿉니다.

```yaml
type: tile
entity: climate.YOUR_VIRTUAL_ENTITY
show_entity_picture: true
```

HA 문서: https://www.home-assistant.io/dashboards/tile/ 및 https://contributors.home-assistant.io/core/entities/entity-class/

## v0.1.2 업데이트

- v0.1.1의 기능을 유지하고, HA 2026.3 이상에서 사용하는 난방 통합 아이콘(256px, 512px)을 추가했습니다.
- 기존 폴더를 덮어쓴 뒤 HA Core를 재시작하고 브라우저를 새로고침하세요. 캐시된 아이콘은 즉시 바뀌지 않을 수 있습니다.

## v0.1.1 업데이트

1. 가상 난방에서 Stop heating을 눌러 원본 OFF를 확인하고 HA 백업을 만듭니다.
2. 기존 `custom_components/heating_controller/`를 새 버전 폴더로 덮어쓰고 HA Core를 재시작합니다.
3. 기존 헬퍼를 삭제하거나 다시 등록할 필요가 없습니다. 기존 주기와 난방 시간 설정은 보존하고, 새로 생성하는 헬퍼의 기본값만 60/10분으로 변경합니다.
4. Timer duration은 시간 단위로 표시됩니다(120분 → 2시간). 기존 설정이 30분 배수가 아니면 다음 타이머 설정만 30분 단위로 내림(최소 30분)하며, 이미 시작한 타이머의 절대 종료 시각은 유지합니다. 30분 미만의 기존 설정도 이제 최소 30분입니다.
5. Timer duration 엔티티 ID는 유지합니다. 이전 자동화에서 분 단위 수치를 쓰던 경우 시간 단위로 바꾸세요(예: 120 → 2). HA 엔티티 설정에서 단위를 별도로 변경했다면 시간(h)을 선택하세요.

## HACS 설치 (사용자 지정 저장소)

1. HACS에서 오른쪽 위 메뉴 → 사용자 지정 저장소(Custom repositories)를 엽니다.
2. `https://github.com/eggwizard/ha-heating-controller` 를 입력하고 유형은 Integration으로 선택합니다.
3. Heating Controller를 다운로드합니다. 프리릴리즈가 있는 경우 실험 버전임을 확인한 후 선택하세요.
4. HA Core를 재시작하고 설정 → 기기 및 서비스 → 헬퍼 → 헬퍼 만들기에서 Heating Controller를 등록합니다.
5. 이전에 수동 설치했다면 기존 헬퍼를 삭제하지 말고 백업 후 업데이트하세요.

현재 HACS 기본 카탈로그에 등록된 통합은 아니며 실제 HACS 설치 검증은 진행 중입니다.

## 원본 엔티티 요구 사항

예: `climate.bedroom`. Heat/Off 전용 모드 및 목표 온도 설정을 지원해야 합니다. 난방 전용 엔티티의 `climate.set_temperature` 호출에 `hvac_mode: heat`를 함께 전달하는 방식이 지원되어야 합니다. 모든 제조사에서 동작한다고 보장하지 않습니다.

## 조작

- **Climate HVAC mode:** Heat / Off. Off는 타이머까지 종료하고 꺼짐 확인 후 원래 장치에 제어권을 반환합니다. Heat가 이미 활성일 때 다시 누르면 기존 주기를 재설정하지 않습니다.
- **Preset:** normal(일반 난방) / cyclic(주기 난방). 꺼짐에서 선택하면 다음 시작부터 반영됩니다. 켜져 있는 원본에 대해 프리셋을 선택하면 즉시 제어권을 취득합니다.
- **Cycle period:** 한 주기의 총 길이, 분 단위(10–1440), 기본 60분.
- **Heating time:** 주기 안에서 난방이 허용되는 시간(1–주기). 기본값 60/10 = 10분 허용, 50분 휴지. 주기보다 큰 값은 거절합니다. 설정을 바꾸면 기존 anchor 기준으로 즉시 재계산합니다. 현재 난방 시간보다 주기를 줄이려면 난방 시간을 먼저 줄이세요.
- **Timer duration:** 0.5–24시간, 0.5시간(30분) 간격. 기본 2시간. 활성 타이머 중 설정값을 바꾸는 것은 다음번 시작에만 반영됩니다.
- **Shutdown timer switch:** 켜면 즉시 현재/선택된 난방 프리셋을 시작(기존 세션이면 유지)하고 종료 시각을 저장합니다. 끄면 타이머만 취소되며 난방은 계속됩니다. 종료 시점에는 일반/주기 난방과 무관하게 OFF가 최우선입니다.
- **Stop heating button:** 타이머 취소 및 난방 중지. 원본이 사용 불가일 때도 중지 의도를 저장하고 복귀 시 OFF를 시도합니다.
- **Heating phase:** manual / normal / heating_window / resting / stopping. heating_window는 가열 허용 구간이지 확인된 밸브 개방 상태가 아닙니다.
- **Timer remaining / Phase remaining:** 남은 시간 분 단위 올림. 다음 의미 있는 전환이 없으면 phase remaining은 unknown입니다.
- **Controller status:** manual, matched, waiting_confirmation, unavailable, external_override, command_failed, not_confirmed 등의 상태 또는 오류. matched는 원본 HA 상태 일치이며 독립적인 물리적 밸브 검증이 아닙니다.

모든 엔티티는 한 가상 Device에 등록됩니다. 실제 엔티티 ID는 지정한 기기 이름과 HA 레지스트리에 따라 생성됩니다.

### 대시보드 구성 추천

- Climate: thermostat 또는 tile 카드
- Numbers: cycle period, heating time, timer duration
- Switch: shutdown timer
- Sensors: timer remaining, phase, phase remaining, status
- Button: stop heating

### COMMAX의 특성

원본에서 OFF일 때 목표 온도가 5°C로 바뀔 수 있고, OFF 상태에서는 단순 온도 명령이 무시됩니다. 관리 제어기는 사용자가 정한 목표를 별도 저장하고 ON 전환 시 `climate.set_temperature`에 `hvac_mode: heat`를 포함합니다. 원본 COMMAX 소스에서 이 호출이 지원되는 것을 확인했습니다. 설치 시 목표 온도는 사용자가 설정하며, 활성 상태의 원본을 인수할 때 정상적인 원본 목표 온도를 보존합니다. 미지원 원본에서 이 서비스 조합이 동작하지 않을 수 있으므로 실제 테스트가 필수입니다.

통신 상태만으로 온수 유량과 밸브 상태를 알 수 없습니다. 일부 원본 COMMAX 엔티티에는 `hvac_action`도 없습니다. 원본 모드가 heat일 때 실제 난방 중인지 모르면 가상 엔티티도 모른다고 표시합니다. 원본 off 상태에서 주기 난방 휴지 중이면 가상 모드는 heat, action은 idle을 나타냅니다.

## 상태 복구 및 제어권

- 제어기는 UTC epoch 시각으로 주기 시작과 타이머 종료 시점을 저장합니다. HA 재시작 후 현재 시각을 기준으로 해당 단계만 복구하고 지난 명령을 일괄 재생하지 않습니다. 타이머가 HA 종료 중 만료되면 재접속 시 OFF를 우선합니다.
- 5초 검토 주기 + 상태 변경 이벤트를 사용합니다. 원본과 목표가 일치하면 명령을 보내지 않습니다. 클라우드 폴링/서비스 응답 지연으로 실제 전환은 늦어질 수 있습니다.
- 동일한 미확인 명령은 45초 간격으로 재시도합니다. 한 HEAT 명령이 세 번 미확인되면 제어 세션을 중단하고 OFF를 요구합니다. OFF는 확인될 때까지 제한된 빈도로 계속 시도합니다. HA 원본이 낙관적인 상태를 반환할 수 있으므로 HA 상태 일치가 물리적 성공 보장은 아닙니다.
- 원본이 안정된 상태에서 직접 월패드로 모드를 바꾸면 감지 가능한 경우 프로그램을 해제하고 타이머도 취소합니다. 안정된 HEAT 상태에서 온도를 직접 바꾸면 새 목표를 받아들입니다. 상태 변화가 없는 조작, 통신 지연 또는 단계 경계와 동시에 일어난 조작은 구분할 수 없으므로 정지 버튼을 우선 사용하세요.
- 최초 등록·손상된 저장값·확인된 OFF 후에는 passive 상태로 동작합니다. 단순히 통합을 추가한다고 이미 켜진 난방을 끄지 않습니다. 삭제/언로드는 난방 OFF 요청이 아니므로 제거 전 반드시 정지합니다.
- 소스 엔티티 ID를 변경하면 통합을 다시 로드합니다. 안정된 엔티티 레지스트리 ID가 있는 경우 시작 시 새 ID를 찾아갑니다.

## 현장 인수 테스트

1. 현재 꺼진 난방 엔티티 하나를 소스로 등록. 설치만으로 기존 난방이나 에어컨 상태가 변하지 않는지 확인.
2. 기존 COMMAX에서 원하는 목표를 확인하고 가상 제어기 목표를 정상적인 범위로 설정. OFF 상태에서 목표만 바뀌고 실제 원본은 켜지지 않는지 확인.
3. normal → Heat. 원본 COMMAX가 heat, 목표가 일치하는지 및 기존 조절기의 반영을 확인. Stop heating으로 OFF 확인.
4. cyclic → 주기 15분, 난방 3분 → Heat. 한두 주기를 관찰. 휴지 중 원본은 OFF이고 가상 Climate는 Heat 유지. 다음 주기에 저장한 목표로 재개되는지 확인.
5. normal과 cyclic 종료 타이머를 각각 최소 0.5시간으로 테스트. 종료 후 원본 OFF 및 타이머 해제 확인. 취소 동작도 확인.
6. 실제 부하와 안전한 실내 조건에서 HA Core 재시작을 시험. 타이머 기대 종료 시간 유지 및 재시작 후 일치 확인. 고의 통신 중단 실험은 실제 난방이 계속될 위험이 있으므로 원본이 OFF일 때 수행하거나 현장에서 안전하게 직접 중지할 수 있을 때만 진행.
7. 벽면 조절기에서 직접 모드/온도 변경. 예상 정책과 실제 결과를 확인. 전부 통과한 후 나머지 방 등록.

## 개발

```sh
python -m unittest discover -s tests -v
python -m compileall -q custom_components
```

- scheduler.py: 입력 검증, 시각 기반 계산, 목표와 관측값 비교.
- controller.py: 원본 HA 상태 읽기, 직렬 명령 실행, 복구, 제한적 재시도, 저장.
- climate/number/switch/sensor/button.py: HA 표준 엔티티 인터페이스.
- config_flow.py: HA UI 등록 및 중복/원본 기능 검증.
- tests/: 순수 스케줄러 및 가짜 HA 서비스로 컨트롤러 검증.

참고: https://github.com/yoonpooh/homeassistant-commax-iot/blob/master/custom_components/commax_iot/climate.py
HA Climate API: https://developers.home-assistant.io/docs/core/entity/climate/
