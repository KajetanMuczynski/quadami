# SPDX-License-Identifier: GPL-3.0-or-later
import sys, collections
sys.path.insert(0, "/tmp/disprove_c")
import mycheck
for run, set_name in (("f1aa5d60e318+f2ea0b1b", "axe"), ("f1aa5d60e318+1695cfb9", "primitives"), ("f1aa5d60e318+1695cfb9", "closed")):
    c = collections.Counter(); worst_cap = 0.0; shown = 0
    for name, record, dump in mycheck.dumps("/home/claude/ar-work/runs/" + run, set_name):
        if dump is None: continue
        nodes = {int(k): v for k, v in dump["nodes"].items()}
        edges = dump["edges"]
        c["solves"] += 1
        worst_cap = max(worst_cap, record["tq_kept"] / (200.0 * len(edges)))
        c["failure_nonzero"] += record["tq_failure"] != 0
        c["stage_one_zeros"] += int(record["tq_stage_one_zeros"])
        # nodes the paper's T-mesh does not have: two straight arms, not critical (kept because one arm is held and the other not)
        for n, v in nodes.items():
            arms = v[3]
            if not v[0] and len(arms) == 2 and abs(arms[0][2] - arms[1][2]) == 2:
                c["two_armed_straight_nodes_kept"] += 1
                c["...with_one_critical_arm"] += edges[arms[0][0]][3] != edges[arms[1][0]][3]
                a, b = edges[arms[0][0]], edges[arms[1][0]]
                # would one merged edge round differently from the two pieces?
                c["...pieces_both_0_but_sum_ideal_over_half"] += (a[6] == 0 and b[6] == 0 and a[2] + b[2] > 0.5)
            # cones must be critical; corners of held lines
            if v[2] and v[1] != 4 and not v[0]: c["cone_not_critical"] += 1
            crit_arms = [o for e, end, o in arms if edges[e][3]]
            if not v[0] and len(crit_arms) >= 2 and any((p - q) % 2 for p in crit_arms for q in crit_arms): c["held_corner_not_critical"] += 1
            if not v[0] and len(crit_arms) == 1: c["held_line_end_not_critical"] += 1
            if v[0] and v[2] and v[1] == 4 and not crit_arms: c["regular_critical_no_held_arm(start point)"] += 1
        c["cones"] += int(record["tmesh_cones"]); c["start_points"] += int(record["tmesh_start_points"]); c["critical_nodes"] += int(record["tq_critical_nodes"])
        if shown < 3 and c["solves"] % 7 == 1:
            shown += 1
            implied = sum(sum(edges[e][6] for e in cell[0][0]) * sum(edges[e][6] for e in cell[1][0]) for cell in dump["cells"])
            ideal = sum(sum(edges[e][2] for e in cell[0][0]) * sum(edges[e][2] for e in cell[1][0]) for cell in dump["cells"])
            energy1 = sum((e[5] / e[2] - 1) ** 2 for e in edges); energy2 = sum((e[6] / e[2] - 1) ** 2 for e in edges)
            print("  %s %s: implied %d (reported %d), ideal %.6f (reported %.6f, map area %.6f, target %s), energy I %.6g (rep %.6g) II %.6g (rep %.6g)" % (
                set_name, name if set_name != "axe" else "solve %d" % c["solves"], implied, record["tq_implied_quads"], ideal, record["tq_ideal_quads"], record["tmesh_map_area"], record["target_quads"],
                energy1, record["tq_energy_one"], energy2, record["tq_energy_two"]))
    print(set_name, dict(c), "largest kept/cap %.4f" % worst_cap)
