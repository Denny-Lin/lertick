#!/bin/bash
set -u
here=$(cd "$(dirname "$0")" && pwd -P) || exit 2
[ $# = 1 ] || { echo "usage: run.sh DIR"; exit 2; }
dir=$1
[ -e "$dir" ] && { echo "$dir is there: nothing done"; exit 2; }
mkdir "$dir" || exit 2
bad=0
say() {
	echo "$*"
	echo "$*" >> "$dir/summary.txt" || bad=1
}
CASES="case_table case_idle case_novote case_fixed case_samekey case_remote"
CASES="$CASES case_remote_fail case_wrong case_bound"
# NAME MUTANT WANT_EXIT LAST_LINE [DONE_CASE...]
one() {
	local name=$1 mut=$2 want=$3 last=$4 rc got exp
	shift 4
	exp="$*"
	if ! bash "$here/build.sh" "$dir/$name" $mut > "$dir/$name.build" 2>&1; then
		say "$name: does not build ($dir/$name.build)"; bad=1; return
	fi
	"$dir/$name/cw-check" > "$dir/$name.out" 2>&1
	rc=$?
	echo $rc > "$dir/$name.exit" || { say "$name: $name.exit not written"; bad=1; }
	got=$(sed -n 's/^done //p' "$dir/$name.out" | tr '\n' ' ' | sed 's/ $//')
	if [ "$rc" = "$want" ] && tail -n 1 "$dir/$name.out" | grep -q "$last" &&
	   [ "$got" = "$exp" ]; then
		say "$name: as said, exit $rc, done: ${got:-none}"
	else
		say "$name: NOT as said (exit $rc, want $want; done: ${got:-none}; want: ${exp:-none}; last: $(tail -n 1 "$dir/$name.out"))"
		bad=1
	fi
}
one clean "" 0 "^all checks passed$" $CASES
one x-shift-first shift-first 16 "check 6 failed"
one x-skip-remote-pref skip-remote-pref 25 "check 15 failed" \
	case_table case_idle case_novote case_fixed case_samekey
if [ $bad = 0 ]; then
	say "run.sh: all as said"
else
	say "run.sh: NOT all as said"
fi
# a summary line not written counts too
[ $bad = 0 ] && exit 0
exit 1
