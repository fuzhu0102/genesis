"""本人共用的动作程序。没有全局目标、冲动分数或运动系统的提议入口。"""
from dataclasses import dataclass
from frame import Choice, Point, distance


SOCIAL = ('offer', 'give', 'take')


@dataclass(frozen=True)
class Program:
    owner: str
    tick: int
    source: str
    grant: tuple[Choice, ...]
    aim: str  # Only the purpose of an actual instruction, never the current topic.
    interrupted: Point | None = None  # Absolute target of an inhibited automatic step.

    @property
    def stop(self):
        return self.source == 'decline'


def prepare(owner, tick, at, prior, last, routine):
    """Keep a committed sequence in place. Practice can mobilize a free effector.

    The motor queue is not an input: advance the person's own instruction
    only on evidence that the preceding action occurred.
    """
    if prior is not None:
        if (not last or (prior.owner, prior.tick, last.tick) != (owner, tick - 1, tick - 1)
                or any(c.verb in SOCIAL or c.peer for c in prior.grant[1:])):
            raise ValueError('invalid previous instruction')
        if len(prior.grant) > 1 and last.outcome not in ('blocked', 'still'):
            first = prior.grant[0]
            if (prior.source not in ('thought', 'ongoing') or not prior.aim or first.verb in SOCIAL
                    or first.verb != last.verb or first.peer or prior.aim != last.goal
                    or (first.target is not None and first.target != last.at)):
                raise ValueError('unconfirmed instruction')
            return Program(owner, tick, 'ongoing', prior.grant[1:], prior.aim)
    if routine is None:
        return Program(owner, tick, 'idle', (), '')
    c = routine.step
    if ((routine.owner, routine.tick) != (owner, tick)
            or c.verb != 'move' or c.peer or c.target is None or distance(c.target, at) != 1):
        raise ValueError('not a local practiced movement')
    if routine.practice is None:
        i, j = routine.evidence
        if not 0 <= i < j < tick:
            raise ValueError('invalid practice dates')
    else:
        cue = routine.practice
        if (routine.evidence or not 2 <= cue.strength <= tick
                or cue.stride != (c.target[0] - at[0], c.target[1] - at[1])):
            raise ValueError('inconsistent procedural evidence')
    return Program(owner, tick, 'habit', (c,), '')
