"""An import-linter contract: every test, a file named test_*, imports a Voicewell module only where that module is
an interface, one the contract names or a port's, beside its fake. It names each import that reaches past one."""

from grimp import ImportGraph
from importlinter import Contract, ContractCheck, fields, output
from importlinter.domain import helpers


class TestsEnterAtInterfaces(Contract):
    """Broken by each import a test makes of a Voicewell module that is no interface."""

    type_name = "tests_enter_at_interfaces"

    interfaces = fields.ListField(subfield=fields.ModuleExpressionField())

    def check(self, graph: ImportGraph, verbose: bool) -> ContractCheck:
        named = helpers.module_expressions_to_modules(graph, self.interfaces, as_packages=False)  # type: ignore[arg-type]  # it types a field, not what it holds
        ports = {module.removesuffix(".fake") for module in graph.modules if module.endswith(".fake")}
        interfaces = {module.name for module in named} | ports
        roots = tuple(f"{root}." for root in self.session_options["root_packages"])
        reaching = sorted(
            f"{test} -> {imported} (l.{', '.join(str(detail['line_number']) for detail in details)})"
            for test in graph.modules
            # The Benchmark's folder test_set is no test.
            if test.rpartition(".")[2].startswith("test_") and not graph.find_children(test)
            for imported in graph.find_modules_directly_imported_by(test)
            if imported.startswith(roots) and imported not in interfaces
            for details in [graph.get_import_details(importer=test, imported=imported)]
        )
        return ContractCheck(kept=not reaching, metadata={"reaching": reaching})

    def render_broken_contract(self, check: ContractCheck) -> None:
        output.print_error("Each import of a module inside a program, past its interface:", bold=False)
        output.new_line()
        for reach in check.metadata["reaching"]:
            output.print_error(f"- {reach}", bold=False)
            output.new_line()
