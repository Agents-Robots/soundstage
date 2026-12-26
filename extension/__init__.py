"""SoundStage in Blender: a tab in the sidebar of the 3D view that puts sounds on objects and renders the mix.

The engine is the Python package ``soundstage``, installed by Blender from the wheels of this extension. The panel
edits the same tags, speakers and settings that scripts and the command line use (access.py), and a render is
``soundstage make`` in a program of its own (job.py), so that both ways give the same file. Behaviour:
docs/spec/extension.md.
"""

from . import job, operators, panels, props

MODULES = (props, operators, panels, job)


def register() -> None:
    for module in MODULES:
        module.register()


def unregister() -> None:
    for module in reversed(MODULES):
        module.unregister()
