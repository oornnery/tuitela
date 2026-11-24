"""Inline mode: small UIs in the middle of a plain script, drawn below the prompt.

Each one takes only the rows it needs, stays in the scrollback when it ends and hands back its final model, so the
script goes on with a plain `print`. One file per example; run one, or all of them in a row:

    uv run python -m examples.inline              # every example, one after the other
    uv run python -m examples.inline confirm      # one of: confirm choose checklist text masked password
                                                  #         progress spinner table
"""
