#!/bin/sh
set -eu
dir=result/rate-samples
mkdir "$dir"
for client in $(seq 0 15); do
    lag=7
    if test "$client" -eq 0; then lag=0; fi
    printf '%s 1 20 0 1412880499 125 %s\n' "$client" "$lag" >> "$dir/good.log"
    printf '%s\n' "$lag" >> "$dir/expected-lag"
done
/usr/bin/busybox awk -v lag_output="$dir/lag" -f schedselect/rate-samples.awk \
    "$dir/good.log" > "$dir/duration"
test "$(wc -l < "$dir/duration")" -eq 16
test "$(wc -l < "$dir/lag")" -eq 16
test "$(sort -u "$dir/duration")" = 20
cmp "$dir/expected-lag" "$dir/lag"
sed 's/print \$7 > lag_output/print $4 > lag_output/' schedselect/rate-samples.awk > "$dir/wrong-column.awk"
/usr/bin/busybox awk -v lag_output="$dir/wrong-column.lag" -f "$dir/wrong-column.awk" \
    "$dir/good.log" > "$dir/wrong-column.duration"
if cmp -s "$dir/expected-lag" "$dir/wrong-column.lag"; then exit 1; fi

for fault in short extra lag text missing; do
    case "$fault" in
        short) sed '1s/ 0$//' "$dir/good.log" ;;
        extra) sed '1s/$/ 0/' "$dir/good.log" ;;
        lag) sed '1s/ 0$/ 21/' "$dir/good.log" ;;
        text) sed '1s/ 20 / skipped /' "$dir/good.log" ;;
        missing) sed '1d' "$dir/good.log" ;;
    esac > "$dir/$fault.log"
    rc=0
    /usr/bin/busybox awk -v lag_output="$dir/$fault.lag" -f schedselect/rate-samples.awk \
        "$dir/$fault.log" > "$dir/$fault.duration" || rc=$?
    test "$rc" -eq 1
done
echo "offered log parser controls passed"
