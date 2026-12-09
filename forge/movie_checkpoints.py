"""Prepare and verify gameplay witnesses for imported movies."""

from . import movies
from .adapters import batman
from .project import ForgeError


PROFILES = {
    'c95149c392ce42903d2192e20ddbb53c3f524e2931716970d88ae8565c2fab8d': {
        'before': [[0xab, 0]], 'after': [[0xab, 1]], 'health': 0xb1, 'max_health': 10,
        'label': 'Street Fighter 2010 first arena progression',
    },
    batman.BASE_SHA256: {
        'before': [[0xd0, 1], [0xe8, 0]], 'after': [[0xd0, 4], [0xe8, 2]],
        'health': 0xb7, 'max_health': 8, 'label': 'Batman opening street to next area',
    },
}


def pairs(values):
    return '{' + ','.join('{%d,%d}' % tuple(pair) for pair in values) + '}'


def configuration(cart, checks, last):
    if checks is not None:
        checks = movies.checkpoints(checks, last)
        values = ','.join(f'{{{check["frame"]},{pairs(check["memory"])}}}' for check in checks)
        return f'local movieChecks, movieProfile = {{{values}}}, nil\n', checks, None
    profile = PROFILES.get(cart.sha256)
    if profile is None:
        raise ForgeError('This ROM has no automatic movie checkpoint. Supply verified RAM checkpoints for the route.')
    values = ('{' + pairs(profile['before']) + ',' + pairs(profile['after'])
              + f',{profile["health"]},{profile["max_health"]}' + '}')
    return f'local movieChecks, movieProfile = {{}}, {values}\n', None, profile


def verified(output, expected, profile, last):
    matches, transitions = [], []
    try:
        for line in output.splitlines():
            if not line.startswith('MOVIE '):
                continue
            _, kind, *values = line.split()
            if kind == 'mismatch':
                frame, address, seen = map(int, values)
                raise ForgeError(f'Movie did not sync at frame {frame}: RAM ${address:04X} was {seen}.')
            if kind == 'match' and expected is not None:
                frame, = map(int, values)
                matches.append(frame)
            elif kind == 'transition' and profile is not None:
                before, after, health = map(int, values)
                if not 1 <= before < after <= last or not 1 <= health <= profile['max_health']:
                    raise ValueError()
                transitions.append((after, health))
            else:
                raise ValueError()
    except ForgeError:
        raise
    except ValueError as error:
        raise ForgeError('Mesen returned malformed movie verification data.') from error
    if expected is not None:
        if matches != [check['frame'] for check in expected]:
            raise ForgeError('Mesen did not verify all of the supplied movie checkpoints.')
        return {'method': 'ram-checkpoints', 'checks': expected}
    if len(transitions) != 1:
        raise ForgeError('Movie did not reach the expected gameplay transition. Extend the audit endpoint or supply RAM checkpoints.')
    frame, health = transitions[0]
    return {'method': 'gameplay-transition', 'checks': [
        {'frame': frame, 'label': profile['label'], 'memory': [*profile['after'], [profile['health'], health]]}
    ]}
