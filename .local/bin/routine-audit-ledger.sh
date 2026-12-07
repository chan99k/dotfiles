#!/usr/bin/env bash
# 루틴 감사 원장(TSV)을 관리한다. 감사 루틴이 건수 계산과 연속 판단을 손으로 하지 않게 하려고 둔다.
#
# Usage:
#   routine-audit-ledger.sh add <date> <routine> <verdict> <reason> <blocked_domains> <seconds> <rerun Y|N>
#   routine-audit-ledger.sh recent [days]            최근 N일(기본 7) 행 출력
#   routine-audit-ledger.sh streak <routine> <domain> 가장 최근 감사일부터 그 도메인이 연속으로 차단된 일수
#   routine-audit-ledger.sh avg <routine> [days]      최근 N일(기본 7) 실행 시간 평균(초, 정수). 기록 없으면 0
#   routine-audit-ledger.sh rerun <routine> <date>    그 날짜에 재실행 기록이 있으면 Y, 없으면 N
#   routine-audit-ledger.sh last-date                 원장에 있는 가장 최근 날짜. 비어 있으면 빈 줄
#
# verdict: 정상 | 경고 | 실패 | 연속실패 | 해당없음 | 꺼짐 | 감사불가
# date: YYYY-MM-DD (KST). 원장 위치는 ROUTINE_AUDIT_LEDGER 로 바꿀 수 있다(테스트용).
# Exit codes: 0 ok, 2 bad input or missing tool.
set -euo pipefail

fail() { echo "FAIL: $*" >&2; exit 2; }

LEDGER="${ROUTINE_AUDIT_LEDGER:-$HOME/.local/state/routine-audit/ledger.tsv}"
HEADER=$'date\troutine\tverdict\treason\tblocked_domains\tseconds\trerun'

command -v awk >/dev/null || fail "awk 가 없습니다"

ensure_ledger() {
  mkdir -p "$(dirname "$LEDGER")"
  [ -f "$LEDGER" ] || printf '%s\n' "$HEADER" > "$LEDGER"
}

valid_date() { [[ "$1" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; }

# 탭과 줄바꿈이 섞이면 TSV 가 깨지므로 공백으로 바꾼다.
clean() { printf '%s' "$1" | tr '\t\r\n' '   '; }

# macOS 와 GNU date 모두에서 N일 전 날짜를 구한다.
days_ago() {
  date -v-"$1"d +%Y-%m-%d 2>/dev/null || date -d "$1 days ago" +%Y-%m-%d
}

cmd="${1:-}"
[ -n "$cmd" ] || fail "명령이 없습니다 (add|recent|streak|avg|rerun|last-date)"
shift

case "$cmd" in
  add)
    [ "$#" -eq 7 ] || fail "add 는 인자 7개가 필요합니다"
    d="$1"; routine="$2"; verdict="$3"; reason="$4"; domains="$5"; secs="$6"; rerun="$7"
    valid_date "$d" || fail "날짜 형식이 아닙니다: $d"
    case "$verdict" in 정상|경고|실패|연속실패|해당없음|꺼짐|감사불가) ;; *) fail "알 수 없는 verdict: $verdict" ;; esac
    [[ "$secs" =~ ^[0-9]+$ ]] || fail "seconds 는 0 이상의 정수여야 합니다: $secs"
    case "$rerun" in Y|N) ;; *) fail "rerun 은 Y 또는 N: $rerun" ;; esac
    [ -n "$routine" ] || fail "routine 이 비었습니다"
    ensure_ledger
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$d" "$(clean "$routine")" "$verdict" \
      "$(clean "$reason")" "$(clean "$domains")" "$secs" "$rerun" >> "$LEDGER"
    ;;
  recent)
    n="${1:-7}"; [[ "$n" =~ ^[0-9]+$ ]] || fail "days 는 정수여야 합니다: $n"
    ensure_ledger
    since="$(days_ago "$n")"
    awk -F'\t' -v s="$since" 'NR==1 || $1 >= s' "$LEDGER"
    ;;
  streak)
    [ "$#" -eq 2 ] || fail "streak 는 routine, domain 이 필요합니다"
    ensure_ledger
    # 그 루틴의 감사 날짜를 최근순으로 보며, 도메인이 빠진 첫 날에서 멈춘다.
    awk -F'\t' -v r="$1" -v dom="$2" '
      NR>1 && $2==r { has[$1] = has[$1] || (index("," $5 ",", "," dom ",") > 0); days[$1]=1 }
      END {
        n=0; for (d in days) list[++n]=d
        for (i=1;i<=n;i++) for (j=i+1;j<=n;j++) if (list[j] > list[i]) { t=list[i]; list[i]=list[j]; list[j]=t }
        c=0; for (i=1;i<=n;i++) { if (has[list[i]]) c++; else break }
        print c
      }' "$LEDGER"
    ;;
  avg)
    [ "$#" -ge 1 ] || fail "avg 는 routine 이 필요합니다"
    n="${2:-7}"; [[ "$n" =~ ^[0-9]+$ ]] || fail "days 는 정수여야 합니다: $n"
    ensure_ledger
    since="$(days_ago "$n")"
    awk -F'\t' -v r="$1" -v s="$since" '
      NR>1 && $2==r && $1>=s && $6>0 { sum+=$6; c++ }
      END { if (c==0) print 0; else printf "%d\n", sum/c }' "$LEDGER"
    ;;
  rerun)
    [ "$#" -eq 2 ] || fail "rerun 은 routine, date 가 필요합니다"
    valid_date "$2" || fail "날짜 형식이 아닙니다: $2"
    ensure_ledger
    awk -F'\t' -v r="$1" -v d="$2" 'NR>1 && $2==r && $1==d && $7=="Y" { f=1 } END { print (f ? "Y" : "N") }' "$LEDGER"
    ;;
  last-date)
    ensure_ledger
    awk -F'\t' 'NR>1 && $1 > m { m=$1 } END { print m }' "$LEDGER"
    ;;
  *)
    fail "알 수 없는 명령: $cmd"
    ;;
esac
