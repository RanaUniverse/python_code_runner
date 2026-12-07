"""
app/shared/read_toml.py

This module will help to read what is in the toml and then
from this value bot will decide what to shows to user
"""

import re
import tomllib
from pathlib import Path

from pydantic import BaseModel, Field, model_validator, ValidationError

#


class Command(BaseModel):

    id: str | None = Field(
        default=None,
        pattern=r"^[a-z0-9_-]+$",
        max_length=20,
    )
    run: str = Field(
        description="The command that will run in backend will be here",
    )
    label: str | None = Field(
        default=None,
        description="What to shows about this command will be here",
    )
    description: str | None = None

    @model_validator(mode="after")
    def populate_defaults(self) -> "Command":
        # 1. Auto-generate a valid ID if omitted
        if not self.id:
            slug = re.sub(r"[^a-z0-9_-]+", "-", self.run.lower()).strip("-")
            self.id = slug[:20] or "cmd"

        # 2. Default label to id
        if not self.label:
            self.label = self.id

        # 3. Default description to `run`
        if not self.description:
            self.description = f"Run `{self.run}`"

        return self


class CloudConfig(BaseModel):
    """
    It will defines how the toml file from the user zip
    will be displayed here
    """

    setup: str | None = None
    commands: list[Command] = []


def load_config(file_location: Path | str) -> CloudConfig | str:
    """
    If this is valid send cloudconfig else wrong error message
    """
    try:
        with open(file_location, "rb") as f:
            raw_data = tomllib.load(f)
        return CloudConfig(**raw_data)

    except tomllib.TOMLDecodeError as e:
        return f"Toml Syntax erro in {file_location}: {e}"

    except ValidationError as e:
        lines = [f"❌ Invalid TOML configuration in '{file_location}':\n"]
        for err in e.errors():
            # err["loc"] looks like: ('commands', 1, 'id')
            loc = err["loc"]
            msg = err["msg"]
            bad_value = err.get("input", "")

            if len(loc) == 3 and loc[0] == "commands":
                cmd_num = loc[1] + 1  # type: ignore # Convert 0-based index to 1-based for humans
                field_name = loc[2]
                lines.append(
                    f"  • Command #{cmd_num} -> '{field_name}': {msg} (got: {bad_value!r})"
                )
            else:
                # For top-level fields like 'setup'
                field_path = ".".join(str(x) for x in loc)
                lines.append(f"  • '{field_path}': {msg}")

        return "\n".join(lines)


if __name__ == "__main__":

    config = load_config("runner_demo.toml")

    print(config)
