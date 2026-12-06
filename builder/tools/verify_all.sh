#!/bin/zsh
# Run every gate on every deliverable: 4 plain styles (out/full) + 4 Nerd styles (out/nerd).
# Exit status non-zero if any font fails.  Usage: tools/verify_all.sh [fulldir] [nerddir]
cd "${0:A:h:h}"
full=${1:-out/full}; nerd=${2:-out/nerd}
py=.venv/bin/python
seqs=$full/seqs.txt
fail=0
for kind in plain nerd; do
  for st in Regular Bold Italic BoldItalic; do
    if [[ $kind == plain ]]; then f=$full/LigaMonaco-$st.ttf; reg=$full/LigaMonaco-Regular.ttf; extra=()
    else f=$nerd/LigaMonacoNerdFont-$st.ttf; reg=$nerd/LigaMonacoNerdFont-Regular.ttf; extra=(--nerd $full/LigaMonaco-$st.ttf); fi
    [[ $st == Regular ]] && extra+=(--outline-identity) || extra+=(--regular $reg)
    out=$($py tools/verify.py $f --seqs-file $seqs $extra 2>&1 | grep -v timestamp)
    res=${out##*$'\n'}
    printf '%-6s %-11s %s\n' $kind $st $res
    if [[ $res != PASS ]]; then fail=1; print -r -- "$out" | sed 's/^/    /'; fi
  done
done
exit $fail
