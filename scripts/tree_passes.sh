# once_per_tree <What> ends the command, saying "<What> already passed on this tree", when it passed on this clean tree
# in any worktree; else the run's pass is kept if the tree stayed clean. A pass of the Tests or the Drawing keeps the
# tree's Drawing, which a cached one puts back; drawing_stored_for <tree> names where. Sourced by an entry command.
# shellcheck shell=bash
# shellcheck source=scripts/entry.sh
source scripts/entry.sh

# A pass holds one tree, which holds the lock files too. 50 trees is guessed: a few days of every worktree's merges. A
# Drawing is about 36 MB.
tree_passes_kept=50
tree_passes="$entry_shared/voicewell-passes"
# Where the Harness leaves the Drawing.
drawing_folder=phone_page/shots
# The Drawing's pass is the Drawing itself.
drawing_pass="The Drawing"

once_per_tree() {
  local tree
  [[ -z "$(git status --porcelain)" ]] || return 0
  tree=$(git rev-parse 'HEAD^{tree}')
  if [[ -e "$tree_passes/$tree/$1" ]]; then
    touch "$tree_passes/$tree"
    echo "$1 already passed on this tree ($tree), so nothing runs again."
    holds_the_drawing "$1" && drawing_restored "$(drawing_stored_for "$tree")"
    entry_succeeds_as "already passed on this tree"
  fi
  tree_passing=$1 tree_passing_from=$tree
  entry_finally tree_passed_if_unchanged
}

drawing_stored_for() { echo "$tree_passes/$1/$drawing_pass"; }

holds_the_drawing() {
  [[ $1 == "The Tests" || $1 == "$drawing_pass" ]]
}

# Records a pass only for the tree the run started on, still checked out with nothing uncommitted, so a file changed
# while the run went on can't be vouched for.
tree_passed_if_unchanged() {
  local status=$1 what=$tree_passing tree=$tree_passing_from
  ((status == 0)) || return 0
  [[ -z "$(git status --porcelain)" && "$(git rev-parse 'HEAD^{tree}')" == "$tree" ]] || return 0
  mkdir -p "$tree_passes/$tree"
  holds_the_drawing "$what" && drawing_kept "$tree"
  # The Drawing passed only if it was kept.
  [[ $what == "$drawing_pass" ]] || touch "$tree_passes/$tree/$what"
  touch "$tree_passes/$tree"
  # The most recently passed or reused trees are kept.
  # shellcheck disable=SC2012 # a tree's name is a hash, with no space or newline for ls to mangle
  ls -t "$tree_passes" | tail -n "+$((tree_passes_kept + 1))" | while read -r old; do rm -rf "${tree_passes:?}/$old"; done
}

# Keeps the Drawing as the tree's if it is a whole Drawing of this very tree: Tests whose seams don't draw leave whatever
# an earlier run drew.
drawing_kept() {
  local kept
  kept=$(drawing_stored_for "$1")
  uv run --locked python scripts/drawing.py whole "$1" || return 0
  rm -rf "$kept" "$kept.keeping"
  copied "$drawing_folder" "$kept.keeping"
  mv "$kept.keeping" "$kept"
}

drawing_restored() {
  local kept="$1"
  [[ -d $kept ]] || return 0
  rm -rf "$drawing_folder.restoring"
  copied "$kept" "$drawing_folder.restoring"
  rm -rf "$drawing_folder"
  mv "$drawing_folder.restoring" "$drawing_folder"
  echo "Its Drawing is back in $drawing_folder/, each picture found by its name in $drawing_folder/index.json."
}

# On the Mac, the copy shares the files' contents until either side changes.
copied() {
  if [[ $(uname) == Darwin ]]; then cp -cR "$1" "$2"; else cp -R "$1" "$2"; fi
}
