from cyclopts import App
from utils4plans.logs import logset

# from msd2.cli.studies.fullrun import fullrun
# from msd2.cli.studies.graphs import graphs
from msd2.cli.studies.totalrun import totalrun

studies_app = App()
# studies_app.command(runstress)
# studies_app.command(windows)
# studies_app.command(ag)
# studies_app.command(fullrun)
studies_app.command(totalrun)
# studies_app.command(graphs)


def main():
    logset()
    studies_app()


if __name__ == "__main__":
    main()
