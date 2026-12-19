#!/bin/sh
# Print a Markdown summary of every audio file changed between BASE and HEAD.
# Used by action.yml; also handy locally:  sh pr-summary.sh origin/main > summary.md
# Exits 1 if any file could not be read, so CI shows the problem instead of hiding it.
BASE="${1:?usage: pr-summary.sh BASE_REF}"
files=$(git -c core.quotepath=off diff --name-only "$BASE"...HEAD -- \
  '*.wav' '*.mp3' '*.ogg' '*.oga' '*.opus' '*.flac' '*.m4a' '*.aac' '*.aif' '*.aiff' '*.wma')
echo "## Audio changes"
[ -z "$files" ] && { echo "No audio files changed."; exit 0; }
status=0
err=$(mktemp)
# One file per line, so names with spaces survive.
printf '%s\n' "$files" | while IFS= read -r f; do
  echo; echo "### \`$f\`"; echo
  # No textconv cache here: it writes a git note, which fails on CI runners with no git identity.
  if out=$(git -c diff.audio.cachetextconv=false diff "$BASE"...HEAD -- "$f" 2>"$err") && ! grep -q "soundiff:" "$err"; then
    echo '```diff'; printf '%s\n' "$out" | sed '1,/^+++ /d'; echo '```'
  else
    echo "> [!WARNING]"; echo "> Could not read this file:"; echo '```'; cat "$err"; echo '```'
    cat "$err" >&2
    echo fail > "$err.failed"
  fi
done
[ -f "$err.failed" ] && status=1
rm -f "$err" "$err.failed"
exit $status
