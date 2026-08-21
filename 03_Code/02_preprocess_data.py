"""Quality control, unit harmonisation, and grid-alignment workflow."""


def preprocess_dataset(*args, **kwargs):
    raise NotImplementedError("Implement after 01_inspect_data confirms variables and units.")


if __name__ == "__main__":
    raise SystemExit("Preprocessing is not enabled in this scaffold.")
