# Sokoban Blitz Solver

[![Make.fun Competition](https://make.fun/bounty/u-bryanphan-sokoban-blitz-fewest-push-solver-in-least-10104419/competition.svg)](https://make.fun/bounty/u-bryanphan-sokoban-blitz-fewest-push-solver-in-least-10104419)
[![Make.fun Rank](https://make.fun/repos/tovant28-gif/sokoban-blitz/rank.svg)](https://make.fun/bounty/u-bryanphan-sokoban-blitz-fewest-push-solver-in-least-10104419)
[![Make.fun Reward](https://make.fun/repos/tovant28-gif/sokoban-blitz/reward.svg)](https://make.fun/bounty/u-bryanphan-sokoban-blitz-fewest-push-solver-in-least-10104419)

Exact fewest-push Sokoban solver for the [Sokoban Blitz: Fewest-Push Solver in Least CPU](https://make.fun/bounty/u-bryanphan-sokoban-blitz-fewest-push-solver-in-least-10104419) bounty on [make.fun](https://make.fun). Pure Python 3 standard library, no network.

## Usage

In grading, the program reads the batch from `/input/<id>.in` and writes one
integer per level to `/output/<id>.out`. With no case file in `/input` it
reads stdin and prints the answers (the free-sample check):

```sh
python3 main.py < sample.txt
```

Input format: line 1 is `T`, then per level a line `R C` followed by `R` lines
of `C` characters (`#` wall, `.` floor, `G` goal, `B` box, `P` player,
`*` box on goal, `+` player on goal). Output: the minimum number of box
pushes that puts every box on a goal, or `-1` if the level cannot be solved.

## Method

Breadth-first search over pushes. A state is `(boxes, player-region)`,
where the player-region is the whole walkable area the player can reach
without pushing, so two states with the same boxes and the player in the
same area count as one. States are packed into single integers (boxes in
the low bits, region above) and regions are grown with bit-parallel flood
fills. All pruning is sound — it never removes a state that could lead to a
solution:

- **Static dead cells**: a floor cell from which no goal is reachable at
  all, and corner cells that are not goals (a box there can never move).
- **2x2 freeze**: a 2x2 block of walls/boxes with no goal in it can never move.
- **Region updates without flooding**: after a push, the new region is the
  old region plus the box's old cell, minus the target — unless removing
  the target splits the region. That is decided in O(1) with the diagonal
  links around the target: if every neighbour of the target in the region
  connects back to the player's new cell through a shared in-region
  diagonal cell, nothing is cut off and no flood is needed. Flood results
  are also cached per level.
- **Early exits**: no boxes / all boxes on goals → `0`; more boxes than
  goals → `-1`; a box starting on a dead cell → `-1`.

Only pushes are counted; the player's free steps cost nothing.

## Checks

- All three public examples pass (`ex1-brief`, `ex2-edges`, `p1-practice`).
- An independent reference solver (Dijkstra over single player steps, where
  a step costs 0 and a push costs 1) agrees on all public examples and on
  395 randomly generated levels with 0 mismatches.
- Practice example (`p1-practice`, same 0.82 s cap as the hidden tests)
  solves in ~0.11–0.14 s of pure solve time on this machine.

## License

MIT — see [LICENSE](LICENSE).
