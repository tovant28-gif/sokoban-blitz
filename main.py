"""Sokoban Blitz: exact fewest-push solver (pure Python 3 stdlib).

Reads a batch of Sokoban levels and writes, one integer per level, the
minimum number of box pushes that puts every box on a goal, or -1 when the
level cannot be solved.

Input layout (per the bounty brief): line 1 is T, then for each level a line
"R C" followed by R lines of C characters: '#' wall, '.' floor, 'G' goal,
'B' box, 'P' player, '*' box on goal, '+' player on goal.

In grading the program reads the batch from /input/<id>.in (the only file in
/input) and writes the answers to /output/<id>.out. When /input holds no
file (e.g. the free-sample check) it reads stdin and prints the answers.

Method: breadth-first search over pushes. A state is (boxes, player-region),
where the player-region is the whole walkable area the player can reach
without pushing, so two states with the same boxes and the player in the
same area count as one. States are packed into single integers (boxes in
the low bits, region above) and regions are grown with bit-parallel flood
fills. Pruning, all sound (never removes a state that could lead to a
solution):

  * static dead cells: a floor cell from which no goal is reachable at all,
    and any corner cell that is not a goal (a box there can never move);
  * 2x2 freeze: a 2x2 block of walls/boxes with no goal in it can never move;
  * early exits: no boxes / all boxes on goals -> 0, more boxes than goals
    -> -1, a box starting on a dead cell -> -1.

Only pushes are counted; the player's free steps cost nothing.
"""

import os
import sys
from collections import deque

DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def _flood(seed, open_mask, width, nledge, nredge):
    """Bit-parallel flood fill: all cells reachable from `seed` in open_mask.

    Neighbours are computed with shifts (up/down by `width`, left/right by
    1 with edge masks stopping wrap-around), so each round expands the
    region by one ring. `nledge`/`nredge` are the complements of the
    left/right edge masks, precomputed by the caller.
    """
    reg = seed
    while True:
        nxt = (
            reg
            | (reg >> width)
            | (reg << width)
            | ((reg >> 1) & nredge)
            | ((reg << 1) & nledge)
        ) & open_mask
        if nxt == reg:
            return reg
        reg = nxt


def _solve_level(nrows, ncols, rows):
    n = nrows * ncols
    full = (1 << n) - 1
    walls = 0
    goals = 0
    boxes = 0
    player = -1
    nboxes = 0
    for r in range(nrows):
        row = rows[r]
        if len(row) < ncols:
            row = row + "#" * (ncols - len(row))
        for c in range(ncols):
            ch = row[c]
            bit = 1 << (r * ncols + c)
            if ch == "#":
                walls |= bit
            elif ch == "G":
                goals |= bit
            elif ch == "B":
                boxes |= bit
                nboxes += 1
            elif ch == "P":
                player = r * ncols + c
            elif ch == "*":
                goals |= bit
                boxes |= bit
                nboxes += 1
            elif ch == "+":
                goals |= bit
                player = r * ncols + c
    if player < 0:
        return -1
    floor = full ^ walls
    if nboxes == 0:
        return 0
    if (boxes & ~goals) == 0:
        return 0
    ngoals = bin(goals).count("1")
    if nboxes > ngoals:
        return -1

    # Edge masks for the flood fill's left/right shifts.
    ledge = 0
    redge = 0
    for r in range(nrows):
        ledge |= 1 << (r * ncols)
        redge |= 1 << (r * ncols + ncols - 1)
    nledge = ~ledge
    nredge = ~redge

    # --- static dead cells -------------------------------------------------
    # (a) a floor cell from which no goal is reachable at all (ignoring
    #     boxes: if even a freely sliding box cannot get there, a pushed
    #     box cannot either).
    reach = _flood(goals, floor, ncols, nledge, nredge)
    dead = floor & ~reach

    # (b) corner cells (walls on two perpendicular sides) that are not
    #     goals: a box there can never be pushed in any direction, so it is
    #     dead. (Wall-adjacent cells in general are NOT dead: a box can
    #     slide along the wall to a cell where it can turn away from it, so
    #     no broader wall rule is applied.)
    for r in range(nrows):
        for c in range(ncols):
            i = r * ncols + c
            if ((floor >> i) & 1) and not ((goals >> i) & 1):
                up = r == 0 or ((walls >> (i - ncols)) & 1)
                dn = r == nrows - 1 or ((walls >> (i + ncols)) & 1)
                lf = c == 0 or ((walls >> (i - 1)) & 1)
                rt = c == ncols - 1 or ((walls >> (i + 1)) & 1)
                if (up or dn) and (lf or rt):
                    dead |= 1 << i

    if boxes & dead:
        return -1

    # --- per-cell push table and 2x2 squares ------------------------------
    # pushes_from[i] = ((target_cell, target_bit, pusher_bit, side1, side2),
    # ...) for the four directions whose target and pusher cells are both
    # inside the board (wall checks happen against the masks at search
    # time); side1/side2 are the cells perpendicular to the push at the
    # box's old cell, or -1 outside the board.
    pushes_from = []
    for i in range(n):
        r, c = divmod(i, ncols)
        opts = []
        for dr, dc in DIRS:
            tr, tc = r + dr, c + dc
            pr, pc = r - dr, c - dc
            if 0 <= tr < nrows and 0 <= tc < ncols and 0 <= pr < nrows and 0 <= pc < ncols:
                t = tr * ncols + tc
                p = pr * ncols + pc
                s1r, s1c = r + dc, c + dr
                s2r, s2c = r - dc, c - dr
                s1 = s1r * ncols + s1c if 0 <= s1r < nrows and 0 <= s1c < ncols else -1
                s2 = s2r * ncols + s2c if 0 <= s2r < nrows and 0 <= s2c < ncols else -1
                opts.append((t, 1 << t, 1 << p, s1, s2))
        pushes_from.append(tuple(opts))

    # squares[i] = [mask4, ...] for every goal-less 2x2 block of cells
    # containing cell i; a block that is all wall-or-box is frozen forever
    # (no box in it can ever move, and it holds no goal to save it).
    squares = [[] for _ in range(n)]
    for r in range(nrows - 1):
        for c in range(ncols - 1):
            cells = (
                r * ncols + c,
                r * ncols + c + 1,
                (r + 1) * ncols + c,
                (r + 1) * ncols + c + 1,
            )
            mask4 = 0
            for cell in cells:
                mask4 |= 1 << cell
            if mask4 & goals:
                continue
            for cell in cells:
                squares[cell].append(mask4)

    # nbr_mask[i]: the in-board neighbours of cell i, as a bit mask.
    # diags[i]: ((diagonal_bit, neighbour_bit, neighbour_bit), ...) for the
    # four diagonal cells around i; each triple links the two neighbours
    # that share that diagonal. Used to test, in O(1), whether removing a
    # cell from a region splits it (see the push loop).
    nbr_mask = []
    diags = []
    for i in range(n):
        r, c = divmod(i, ncols)
        nm = 0
        if r > 0:
            nm |= 1 << (i - ncols)
        if r < nrows - 1:
            nm |= 1 << (i + ncols)
        if c > 0:
            nm |= 1 << (i - 1)
        if c < ncols - 1:
            nm |= 1 << (i + 1)
        nbr_mask.append(nm)
        ds = []
        if r > 0 and c > 0:
            ds.append((1 << (i - ncols - 1), 1 << (i - ncols), 1 << (i - 1)))
        if r > 0 and c < ncols - 1:
            ds.append((1 << (i - ncols + 1), 1 << (i - ncols), 1 << (i + 1)))
        if r < nrows - 1 and c < ncols - 1:
            ds.append((1 << (i + ncols + 1), 1 << (i + ncols), 1 << (i + 1)))
        if r < nrows - 1 and c > 0:
            ds.append((1 << (i + ncols - 1), 1 << (i + ncols), 1 << (i - 1)))
        diags.append(tuple(ds))

    # --- push BFS -----------------------------------------------------------
    # Flood results are cached per level: the region after a push depends
    # only on the new box layout and the cell the player ends on, and the
    # same pair is often reached from several parents.
    fcache = {}
    start_region = _flood(1 << player, floor & ~boxes, ncols, nledge, nredge)
    seen = {boxes | (start_region << n)}
    queue = deque()
    queue.append(boxes | (start_region << n))
    depth = 0
    while queue:
        depth += 1
        for _ in range(len(queue)):
            key = queue.popleft()
            cur_boxes = key & full
            region = key >> n
            b = cur_boxes
            while b:
                bbit = b & -b
                b ^= bbit
                bi = bbit.bit_length() - 1
                for t, tbit, pbit, s1, s2 in pushes_from[bi]:
                    if (tbit & cur_boxes) or (tbit & walls):
                        continue
                    if not (pbit & region):
                        continue
                    if tbit & dead:
                        continue
                    nb = cur_boxes ^ bbit ^ tbit
                    if (nb & ~goals) == 0:
                        return depth
                    # 2x2 freeze around the pushed box.
                    blocked = walls | nb
                    frozen = False
                    for mask4 in squares[t]:
                        if (mask4 & blocked) == mask4:
                            frozen = True
                            break
                    if frozen:
                        continue
                    nopen = floor & ~nb
                    if tbit & region:
                        # The target cell was walkable. The new region is
                        # the old region plus the box's old cell, minus the
                        # target -- unless removing the target splits the
                        # region. It does not split when every neighbour of
                        # the target in the region connects back to the
                        # player's new cell without the target, which the
                        # diagonal links around the target decide: two
                        # neighbours sharing an in-region diagonal cell are
                        # linked, and if all of them link up, nothing is
                        # cut off. Only when that test fails is a flood
                        # needed.
                        rcand = region | bbit
                        pm = nbr_mask[t] & rcand
                        grow = bbit
                        for _ in range(3):
                            new = grow
                            for dbit, ubit, vbit in diags[t]:
                                if rcand & dbit:
                                    if grow & ubit:
                                        new |= vbit
                                    if grow & vbit:
                                        new |= ubit
                            new &= pm
                            if new == grow:
                                break
                            grow = new
                        if grow == pm:
                            nregion = rcand & ~tbit
                        else:
                            ckey = (nb << 8) | bi
                            nregion = fcache.get(ckey)
                            if nregion is None:
                                nregion = _flood(
                                    bbit, nopen, ncols, nledge, nredge
                                )
                                fcache[ckey] = nregion
                    elif (s1 < 0 or not ((1 << s1) & nopen & ~region)) and (
                        s2 < 0 or not ((1 << s2) & nopen & ~region)
                    ):
                        # The target was not walkable and neither side cell
                        # of the box's old cell opens new ground, so the
                        # region only gains the box's old cell: no flood.
                        nregion = region | bbit
                    else:
                        # Pushing the box opened a side passage the player
                        # could not reach before: flood again.
                        ckey = (nb << 8) | bi
                        nregion = fcache.get(ckey)
                        if nregion is None:
                            nregion = _flood(
                                bbit, nopen, ncols, nledge, nredge
                            )
                            fcache[ckey] = nregion
                    nkey = nb | (nregion << n)
                    if nkey not in seen:
                        seen.add(nkey)
                        queue.append(nkey)
    return -1


def _solve_all(text):
    lines = text.splitlines()
    if not lines:
        return []
    t = int(lines[0].split()[0])
    idx = 1
    answers = []
    for _ in range(t):
        while idx < len(lines) and lines[idx] == "":
            idx += 1
        r, c = lines[idx].split()
        idx += 1
        nrows, ncols = int(r), int(c)
        rows = lines[idx:idx + nrows]
        idx += nrows
        answers.append(_solve_level(nrows, ncols, rows))
    return answers


def main():
    # In grading /input holds exactly the case file. Take the first file
    # there that looks like a batch: at most 32 levels of 12x12 plus
    # headers is a few KiB, and it starts with the level count. Anything
    # else in /input is not the case file, so it is skipped; with no case
    # file the program reads stdin instead (the free-sample check).
    in_path = None
    text = None
    try:
        names = sorted(os.listdir("/input"))
    except OSError:
        names = []
    for name in names:
        path = os.path.join("/input", name)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError:
            continue
        first = raw.split(b"\n", 1)[0].strip()
        if len(raw) > 65536 or not first.isdigit():
            continue
        in_path = path
        text = raw.decode("utf-8", "replace")
        break

    if in_path is not None:
        out_name = os.path.splitext(os.path.basename(in_path))[0] + ".out"
        out_path = os.path.join("/output", out_name)
    else:
        text = sys.stdin.read()
        out_path = None

    answers = _solve_all(text)
    out_text = "".join(str(a) + "\n" for a in answers)
    if out_path is not None:
        os.makedirs("/output", exist_ok=True)
        with open(out_path, "w") as f:
            f.write(out_text)
    sys.stdout.write(out_text)


if __name__ == "__main__":
    main()
