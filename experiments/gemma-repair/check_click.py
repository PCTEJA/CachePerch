import click
from click.testing import CliRunner
@click.group(chain=True, invoke_without_command=True)
@click.option("-f", type=click.File("r"))
def cli(f):
    pass
@cli.result_callback()
def process(processors, f):
    for line in f:
        click.echo(line.rstrip("\r\n").upper())
result = CliRunner().invoke(cli, ["-f", "-"], input="alpha\nbeta")
if result.exception:
    import traceback
    traceback.print_exception(result.exception)
    raise AssertionError(repr(result.output))
assert result.output == "ALPHA\nBETA\n", result.output

for hide in (False, True):
    @click.command()
    def interactive():
        click.echo(click.prompt("Input", hide_input=hide))
    assert CliRunner().invoke(interactive, input="test\n").exit_code == 0
    result = CliRunner().invoke(interactive, input="")
    assert result.exit_code == 1 and "Aborted!" in result.output, result
