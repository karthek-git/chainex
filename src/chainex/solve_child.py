"""The solver in a process of its own (see ``planner._solve_isolated``).

Reads a model in text form on standard input, solves it with the same parameters as the service, and writes one line of
JSON: status, objective, bound, seconds and the value of every variable. If CP-SAT aborts, this process dies and the
service goes on.
"""

import json
import sys

from ortools.sat.python import cp_model

from chainex.planner import set_parameters


def main() -> None:
    model = cp_model.CpModel()
    model.proto.parse_text_format(sys.stdin.read())
    solver = cp_model.CpSolver()
    set_parameters(solver, float(sys.argv[1]))
    solver.solve(model)
    response = solver.response_proto
    print(json.dumps([response.status.name, response.objective_value, response.best_objective_bound, response.wall_time, list(response.solution)]))


if __name__ == "__main__":
    main()
