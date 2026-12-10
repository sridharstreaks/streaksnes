"""Command-line entry point for people and coding agents."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from . import adapters, ai, analysis_ai, art, asm, bps, build, completion, discovery, embedded, fds, hook_corpus, hook_verification, host_analysis, host_level, interlude, level_counter, level_probe, mesen, movies, patches, prg, profile_assistant, quality, replay, rom, scene_mapper, server, terrain, tiled, uxrom
from .adapters import batman, chase, mighty_native, mitsume, stallar
from .project import ForgeError, THEMES, apply_plan


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def emit_json(value):
    return json.dumps(value, indent=2) + '\n'


def write_json(path, value):
    path.write_text(emit_json(value), encoding='utf-8')


def read_binary(path, limit=rom.MAX_ROM):
    if path.stat().st_size > limit:
        raise ForgeError(f'{path.name} exceeds the {limit} byte input limit.')
    return path.read_bytes()


def integer(value):
    if value.startswith('$'):
        return int(value[1:], 16)
    return int(value, 16) if value.lower().startswith('0x') else int(value, 10)


def cli():
    parser = argparse.ArgumentParser(prog='python -m forge', description=__doc__)
    options = parser.add_subparsers(dest='action', required=True)
    options.add_parser('serve', help='Run the local Studio.')
    options.choices['serve'].add_argument('--port', type=int, default=8765)
    options.choices['serve'].add_argument('--open', action='store_true')
    arguments = {
        'build': ('Compile a project to .nes', ('project', 'output')),
        'reopen': ('Extract a streaksnes project from its generated .nes', ('rom', 'output')),
        'inspect': ('Read a cartridge header, bank layout and SHA-256', ('rom',)),
        'apply-plan': ('Validate a plan and write the edited project', ('project', 'plan', 'output')),
        'propose': ('Generate a validated OpenAI plan from a text brief file', ('project', 'brief', 'output')),
        'propose-tile': ('Generate a validated OpenAI CHR tile edit from a brief file', ('rom', 'brief', 'output')),
        'read-tiles': ('Export decoded CHR-ROM tiles as JSON', ('rom', 'output')),
        'edit-tiles': ('Apply a SHA-256-bound CHR edit plan', ('rom', 'plan', 'output')),
        'read-chr': ('Extract a contiguous raw .chr tile range', ('rom', 'output')),
        'write-chr': ('Replace a contiguous raw .chr range on a matching base', ('rom', 'payload', 'output')),
        'import-chr': ('Convert a PNG sheet to CHR tiles using four NES colors', ('image', 'output')),
        'import-tiled': ('Import a Tiled JSON map as a validated room project', ('map', 'output')),
        'export-tiled': ('Export a room project as a Tiled JSON map', ('project', 'output')),
        'disassemble': ('Decode a PRG region to JSON, optionally with a FCEUX CDL', ('rom', 'output')),
        'trace': ('Walk static NROM paths from interrupt vectors', ('rom', 'output')),
        'mesen-trace': ('Record CPU RAM and physical PRG access in Mesen', ('rom', 'output')),
        'find-terrain': ('Rank candidate terrain data from a replay in Mesen', ('rom', 'trace', 'output')),
        'verify-terrain': ('Compare background tiles after a controlled PRG edit', ('rom', 'trace', 'plan', 'output')),
        'audit-replay': ('Audit a Studio replay, BK2 or FM2 against a NES cartridge', ('rom', 'trace', 'output')),
        'compare-audits': ('Compare a candidate audit with original-stage references', ('candidate', 'output')),
        'explain-prg': ('Generate AI observations for a PRG listing', ('rom', 'brief', 'output')),
        'edit-prg': ('Apply length-preserving byte edits to a matching PRG', ('rom', 'plan', 'output')),
        'assemble': ('Assemble official 6502 instructions into a raw binary', ('source', 'output')),
        'assemble-host-level': ('Compile tile-map rooms using a reviewed resident art profile', ('spec', 'output')),
        'assemble-interlude': ('Compile a text-only scene using a reviewed resident font', ('spec', 'output')),
        'prove-interlude': ('Verify both choices of the original story demo', ('output',)),
        'find-level-counter': ('Rank RAM bytes across labeled replay windows', ('rom', 'spec', 'output')),
        'verify-level-counter': ('Test stage IDs at a reviewed hook', ('rom', 'trace', 'spec', 'output')),
        'propose-scene-profile': ('Propose resident art and RAM from a Mesen replay', ('rom', 'trace', 'spec', 'output')),
        'export-native-stage': ('Export editable native terrain and enemies', ('rom', 'output')),
        'build-native-stage': ('Compile an authored native stage and BPS patch', ('rom', 'spec', 'output')),
        'verify-corpus': ('Run reviewed hook experiments and emit a compatibility matrix', ('manifest', 'output')),
        'verify-hook': ('Compare a reviewed no-op hook with the original in Mesen', ('rom', 'trace', 'profile', 'output')),
        'scan-host': ('Find observed stage-transition calls and RAM use in Mesen', ('rom', 'trace', 'output')),
        'install-scene': ('Build a BPS patch for a reviewed scene integration', ('rom', 'scene', 'profile', 'output')),
        'inspect-fds': ('List fwNES disk sides, file blocks and offsets', ('disk',)),
        'extract-fds': ('Extract one file payload from a disk side', ('disk', 'output')),
        'replace-fds': ('Replace a same-size file payload on a matching disk', ('disk', 'payload', 'output')),
        'make-patch': ('Create a BPS or IPS patch for a cartridge or disk', ('base', 'target', 'output')),
        'apply-patch': ('Apply a BPS or IPS patch to a cartridge or disk', ('base', 'patch', 'output')),
        'adapters': ('List game adapters and their supported stages', ()),
        'identify-adapter': ('Match a cartridge to an adapter by SHA-256', ('rom',)),
        'verify-adapter': ('Verify a game adapter’s packaged patch and playthroughs', ()),
        'review-adapter': ('Report level design findings and run shortcut checks', ()),
        'replay': ('Run a controller replay and check its RAM and PPU checkpoints', ('rom', 'trace')),
        'discover': ('Search a ROM for a cold-boot-replayable checkpoint', ('rom', 'output')),
        'complete-stage': ('Find and verify a completion replay for a supported ROM', ('rom', 'output')),
        'extend-mighty': ('Build Breakwater as a native Mighty Final Fight round', ('rom', 'output')),
        'extend-chase': ('Build Chase with an appended stage and export its BPS patch', ('output',)),
        'extend-stallar': ('Append columns to Stallar’s opening from the released ROM', ('rom', 'output')),
        'extend-mitsume': ('Insert an authored area into the supported Mitsume ROM', ('rom', 'output')),
        'extend-batman': ('Insert Switchyard Relay and build its BPS patch', ('rom', 'output')),
        'prove-embedded': ('Build and verify the original embedded-stage demo', ('output',)),
    }
    for action, (help_text, positionals) in arguments.items():
        command = options.add_parser(action, help=help_text)
        for position in positionals:
            command.add_argument(position, type=Path)
    options.choices['read-tiles'].add_argument('--start', type=int, default=0)
    options.choices['read-tiles'].add_argument('--count', type=int, default=64)
    options.choices['propose-tile'].add_argument('--index', type=int, required=True)
    options.choices['read-chr'].add_argument('--count', type=integer, required=True)
    for action in ('read-chr', 'write-chr'):
        options.choices[action].add_argument('--start', type=integer, default=0)
    options.choices['import-chr'].add_argument('--slots', type=integer, nargs=4, required=True,
                                              metavar=('COLOR', 'COLOR', 'COLOR', 'COLOR'),
                                              help='Four NES color indices, such as 0x0F 0x21 0x11 0x30')
    options.choices['import-chr'].add_argument('--palette', type=Path)
    options.choices['import-tiled'].add_argument('--legend', type=Path)
    options.choices['import-tiled'].add_argument('--layer')
    options.choices['import-tiled'].add_argument('--title')
    options.choices['import-tiled'].add_argument('--theme', choices=list(THEMES))
    options.choices['export-tiled'].add_argument('--legend', type=Path)
    for action in ('disassemble', 'explain-prg'):
        options.choices[action].add_argument('--offset', type=integer, default=0)
        options.choices[action].add_argument('--count', type=integer, default=42)
        options.choices[action].add_argument('--origin', type=integer)
        options.choices[action].add_argument('--cdl', type=Path)
    options.choices['disassemble'].add_argument('--mapping', type=Path, help='Use sampled PRG windows from a scan-host report')
    options.choices['disassemble'].add_argument('--mapping-index', type=int, default=0)
    options.choices['trace'].add_argument('--count', type=integer, default=512)
    options.choices['mesen-trace'].add_argument('--spec', type=Path)
    options.choices['mesen-trace'].add_argument('--mesen', type=Path)
    options.choices['assemble'].add_argument('--origin', type=integer, default=0x8000)
    options.choices['scan-host'].add_argument('--site', type=integer)
    options.choices['verify-hook'].add_argument('--settle-frames', type=int, default=0)
    for action in ('scan-host', 'verify-hook'):
        options.choices[action].add_argument('--watch', type=integer, action='append', default=[])
    for action in ('find-terrain', 'verify-terrain', 'audit-replay', 'scan-host', 'verify-hook'):
        command = options.choices[action]
        command.add_argument('--mesen', type=Path)
        command.add_argument('--first-frame', type=int, default=1)
        command.add_argument('--last-frame', type=int)
    options.choices['audit-replay'].add_argument('--map', type=Path, dest='tiled')
    options.choices['audit-replay'].add_argument('--checkpoints', type=Path, help='RAM checkpoint array for a movie')
    options.choices['compare-audits'].add_argument('--baseline', type=Path, action='append', required=True)
    options.choices['discover'].add_argument('--budget', type=int, default=discovery.DEFAULT_BUDGET)
    options.choices['discover'].add_argument('--depth', type=int, default=discovery.DEFAULT_DEPTH)
    options.choices['complete-stage'].add_argument('--profile', choices=completion.PROFILES, required=True)
    options.choices['complete-stage'].add_argument('--budget', type=int, default=completion.DEFAULT_BUDGET)
    for action in ('extract-fds', 'replace-fds'):
        options.choices[action].add_argument('--side', type=integer, required=True)
        options.choices[action].add_argument('--index', type=integer, required=True)
    for action in ('replace-fds', 'write-chr'):
        options.choices[action].add_argument('--sha256', required=True)
    options.choices['make-patch'].add_argument('--format', choices=['bps', 'ips'], default='bps')
    options.choices['extend-mighty'].add_argument('--stage', type=Path, default=mighty_native.STAGE)
    options.choices['extend-mighty'].add_argument('--quick-play', action='store_true')
    options.choices['extend-chase'].add_argument('--stage', type=Path, default=chase.STAGE)
    options.choices['extend-stallar'].add_argument('--stage', type=Path, default=stallar.STAGE)
    options.choices['extend-mitsume'].add_argument('--stage', type=Path, default=mitsume.STAGE)
    options.choices['extend-batman'].add_argument('--stage', type=Path, default=batman.STAGE)
    for action in ('verify-corpus', 'find-level-counter', 'verify-level-counter', 'propose-scene-profile', 'install-scene'):
        options.choices[action].add_argument('--mesen', type=Path)
    for action in ('export-native-stage', 'build-native-stage'):
        options.choices[action].add_argument('--adapter', required=True, choices=adapters.NATIVE_STAGE_ADAPTERS)
    options.choices['export-native-stage'].add_argument('--screen', type=integer, action='append', required=True)
    options.choices['find-level-counter'].add_argument('--cartridge-ram', action='store_true')
    options.choices['find-level-counter'].add_argument('--allow-partial', action='store_true')
    options.choices['install-scene'].add_argument('--replay', type=Path, help='Cold-boot coverage replay for an RTS hook')
    for action in ('assemble-host-level', 'assemble-interlude'):
        options.choices[action].add_argument('--origin', type=integer, default=0x8000)
    options.choices['prove-interlude'].add_argument('--mapper', type=int, choices=(1, 2, 3, 4, 7), default=2)
    options.choices['prove-interlude'].add_argument('--mesen', type=Path)
    options.choices['prove-embedded'].add_argument('--stage', type=Path, default=embedded.STAGE)
    options.choices['prove-embedded'].add_argument('--mesen', type=Path)
    options.choices['prove-embedded'].add_argument('--mapper', type=int, choices=(1, 2, 4), default=2)
    options.choices['verify-adapter'].add_argument('adapter', choices=adapters.ADAPTERS)
    options.choices['verify-adapter'].add_argument('--rom', type=Path)
    options.choices['review-adapter'].add_argument('adapter', choices=adapters.ADAPTERS)
    options.choices['review-adapter'].add_argument('--rom', type=Path, required=True)
    options.choices['review-adapter'].add_argument('--stage', type=Path)
    options.choices['review-adapter'].add_argument('--target', type=Path)
    options.choices['review-adapter'].add_argument('--replay', type=Path)
    args = parser.parse_args()

    try:
        match args.action:
            case 'serve':
                server.serve(args.port, args.open)
            case 'build':
                args.output.write_bytes(build.compile_project(read_json(args.project)))
            case 'reopen':
                write_json(args.output, build.reopen(read_binary(args.rom)))
            case 'inspect':
                print(emit_json(asdict(rom.inspect(read_binary(args.rom)))), end='')
            case 'apply-plan':
                write_json(args.output, apply_plan(read_json(args.project), read_json(args.plan)))
            case 'propose':
                write_json(args.output, ai.propose(read_json(args.project), args.brief.read_text(encoding='utf-8')))
            case 'propose-tile':
                write_json(args.output, ai.propose_tile(read_binary(args.rom), args.index, args.brief.read_text(encoding='utf-8')))
            case 'read-tiles':
                write_json(args.output, rom.read_tiles(read_binary(args.rom), args.start, args.count))
            case 'edit-tiles':
                args.output.write_bytes(rom.edit_tiles(read_binary(args.rom), read_json(args.plan)))
            case 'read-chr':
                args.output.write_bytes(rom.raw_chr(read_binary(args.rom), args.start, args.count))
            case 'write-chr':
                args.output.write_bytes(rom.replace_chr(read_binary(args.rom), args.start,
                                                        read_binary(args.payload), args.sha256))
            case 'import-chr':
                palette = art.parse_palette(read_binary(args.palette)) if args.palette else None
                args.output.write_bytes(art.png_to_chr(read_binary(args.image, art.MAX_IMAGE), args.slots, palette))
            case 'import-tiled':
                legend = read_json(args.legend) if args.legend else None
                write_json(args.output, tiled.import_map(read_json(args.map), legend, layer=args.layer,
                                                         title=args.title, theme=args.theme))
            case 'export-tiled':
                legend = read_json(args.legend) if args.legend else None
                write_json(args.output, tiled.export_map(read_json(args.project), legend))
            case 'disassemble' | 'explain-prg':
                log = read_binary(args.cdl) if args.cdl else None
                binary = read_binary(args.rom)
                mapping = None
                if args.action == 'disassemble' and args.mapping:
                    report = read_json(args.mapping)
                    if report.get('rom_sha256') != rom.inspect(binary).sha256:
                        raise ForgeError('The scan report was captured from a different ROM revision.')
                    samples = report.get('observed_prg_windows', [])
                    if not 0 <= args.mapping_index < len(samples):
                        raise ForgeError('The scan report has no mapping at this index.')
                    mapping = [entry.get('prg_offset') for entry in samples[args.mapping_index]['windows']]
                listing = prg.disassemble(binary, args.offset, args.count, args.origin, log, mapping=mapping)
                result = (analysis_ai.explain(listing, args.brief.read_text(encoding='utf-8'))
                          if args.action == 'explain-prg' else listing)
                write_json(args.output, result)
            case 'trace':
                write_json(args.output, prg.trace(read_binary(args.rom), args.count))
            case 'mesen-trace':
                spec = replay.parse_trace(read_binary(args.spec, replay.MAX_TRACE)) if args.spec else {}
                write_json(args.output, mesen.trace(read_binary(args.rom), spec, args.mesen))
            case 'find-terrain' | 'verify-terrain':
                source = read_binary(args.rom)
                trace = replay.parse_trace(read_binary(args.trace, replay.MAX_TRACE))
                frames = {'first_frame': args.first_frame, 'last_frame': args.last_frame}
                if args.action == 'find-terrain':
                    report = terrain.find(source, trace, args.mesen, **frames)
                else:
                    report = terrain.verify(source, trace, read_json(args.plan), args.mesen, **frames)
                write_json(args.output, report)
            case 'audit-replay':
                source = read_binary(args.rom)
                format_name = args.trace.suffix.lower().removeprefix('.')
                options = {'first_frame': args.first_frame, 'last_frame': args.last_frame,
                           'tiled': read_json(args.tiled) if args.tiled else None}
                if format_name in ('bk2', 'fm2'):
                    checks = replay.parse_trace(read_binary(args.checkpoints, replay.MAX_TRACE)) if args.checkpoints else None
                    report = quality.audit_movie(source, read_binary(args.trace, movies.MAX_MOVIE), format_name,
                                                 args.mesen, checks=checks, **options)
                else:
                    if args.checkpoints:
                        raise ForgeError('Use --checkpoints with a BK2 or FM2 movie.')
                    trace = json.loads(read_binary(args.trace, movies.MAX_MOVIE))
                    report = quality.audit(source, trace, args.mesen, **options)
                write_json(args.output, report)
            case 'compare-audits':
                write_json(args.output, quality.compare(read_json(args.candidate), [read_json(path) for path in args.baseline]))
            case 'edit-prg':
                args.output.write_bytes(prg.edit(read_binary(args.rom), read_json(args.plan)))
            case 'assemble':
                source = read_binary(args.source, rom.MAX_ROM).decode('utf-8')
                args.output.write_bytes(asm.assemble(source, origin=args.origin).code)
            case 'assemble-host-level':
                args.output.write_bytes(host_level.compile_scene(read_json(args.spec), args.origin))
            case 'assemble-interlude':
                args.output.write_bytes(interlude.compile_interlude(read_json(args.spec), args.origin))
            case 'prove-interlude':
                base, target, patch, traces, report = interlude.prove(args.mesen, mapper=args.mapper)
                args.output.mkdir(parents=True, exist_ok=True)
                for name, content in (('Signal-Depot.nes', base), ('Signal-Depot-Interlude.nes', target),
                                      ('Signal-Depot-Interlude.bps', patch)):
                    (args.output / name).write_bytes(content)
                for name, trace in traces.items():
                    write_json(args.output / f'{name}-replay.json', trace)
                write_json(args.output / 'proof.json', report)
                print(emit_json(report), end='')
            case 'find-level-counter':
                comparisons = level_counter.load_comparisons(args.spec)
                write_json(args.output, level_counter.discover(read_binary(args.rom), comparisons, args.mesen,
                          cartridge_ram=args.cartridge_ram, allow_partial=args.allow_partial))
            case 'verify-level-counter':
                trace = replay.parse_trace(read_binary(args.trace, replay.MAX_TRACE))
                report = level_probe.verify(read_binary(args.rom), trace, read_json(args.spec), args.mesen)
                write_json(args.output, report)
            case 'propose-scene-profile':
                trace = replay.parse_trace(read_binary(args.trace, replay.MAX_TRACE))
                report = profile_assistant.propose(read_binary(args.rom), trace, read_json(args.spec), args.mesen)
                write_json(args.output, report)
            case 'export-native-stage':
                adapter = adapters.NATIVE_STAGE_ADAPTERS[args.adapter]
                write_json(args.output, adapter.extract(read_binary(args.rom), args.screen))
            case 'build-native-stage':
                adapter = adapters.NATIVE_STAGE_ADAPTERS[args.adapter]
                target, patch, report = adapter.build(read_binary(args.rom), read_json(args.spec))
                args.output.mkdir(parents=True, exist_ok=True)
                (args.output / 'native-stage.nes').write_bytes(target)
                (args.output / 'native-stage.bps').write_bytes(patch)
                write_json(args.output / 'build.json', report)
            case 'verify-corpus':
                write_json(args.output, hook_corpus.run(args.manifest, args.mesen))
            case 'verify-hook':
                trace = replay.parse_trace(read_binary(args.trace, replay.MAX_TRACE))
                report = hook_verification.verify(read_binary(args.rom), trace, read_json(args.profile), args.mesen,
                                                  first_frame=args.first_frame, last_frame=args.last_frame, watches=args.watch,
                                                  settle_frames=args.settle_frames)
                write_json(args.output, report)
            case 'scan-host':
                trace = replay.parse_trace(read_binary(args.trace, replay.MAX_TRACE))
                report = host_analysis.scan(read_binary(args.rom), trace, args.mesen, watches=args.watch, site=args.site,
                                            first_frame=args.first_frame, last_frame=args.last_frame)
                write_json(args.output, report)
            case 'install-scene':
                if any(args.output.resolve() == path.resolve()
                       or (args.output.exists() and path.exists() and args.output.samefile(path))
                       for path in (args.rom, args.scene, args.profile)):
                    raise ForgeError('Choose a patch output path distinct from all inputs.')
                source = read_binary(args.rom)
                cart = rom.inspect(source)
                profile = read_json(args.profile)
                target = scene_mapper.install(source, read_binary(args.scene, uxrom.BANK), profile)
                if profile.get('hook', 'jsr') == 'rts':
                    if args.replay is None:
                        raise ForgeError('RTS hooks need --replay for a cold-boot padding coverage check.')
                    if args.output.resolve() == args.replay.resolve() or (
                            args.output.exists() and args.replay.exists() and args.output.samefile(args.replay)):
                        raise ForgeError('Choose a patch output path distinct from the replay.')
                    trace = replay.parse_trace(read_binary(args.replay, replay.MAX_TRACE))
                    hook_verification.check_rts_padding(source, trace, profile, args.mesen)
                patch = bps.create(source, target, append_from=cart.prg_offset + cart.chr_bytes)
                if bps.apply(source, patch) != target:
                    raise ForgeError('The scene patch did not reproduce the target.')
                args.output.write_bytes(patch)
            case 'inspect-fds':
                print(emit_json(asdict(fds.inspect(read_binary(args.disk)))), end='')
            case 'extract-fds':
                args.output.write_bytes(fds.extract(read_binary(args.disk), args.side, args.index))
            case 'replace-fds':
                args.output.write_bytes(fds.replace(read_binary(args.disk), args.side, args.index,
                                                     read_binary(args.payload), args.sha256))
            case 'make-patch':
                source, target = read_binary(args.base), read_binary(args.target)
                args.output.write_bytes(patches.create(source, target, args.format))
            case 'apply-patch':
                target, _ = patches.apply(read_binary(args.base), read_binary(args.patch, 16 * 1024 * 1024))
                args.output.write_bytes(target)
            case 'adapters':
                print(emit_json(adapters.catalog()), end='')
            case 'identify-adapter':
                print(emit_json(adapters.identify(read_binary(args.rom))), end='')
            case 'verify-adapter':
                adapter = adapters.get(args.adapter)
                print(emit_json(adapters.verify(adapter, read_binary(args.rom) if args.rom else None)), end='')
            case 'review-adapter':
                adapter = adapters.get(args.adapter)
                description = adapter.describe()
                if not description.get('stage_review'):
                    raise ForgeError('Stage review is unavailable for this adapter.')
                if args.replay and not args.target:
                    raise ForgeError('Supply the patched cartridge with --target to review a replay.')
                stage = read_json(args.stage) if args.stage else description['manifest']
                report = adapter.review_map(stage, read_binary(args.rom))
                if report is None:
                    raise ForgeError('Map review is unavailable for this stage layout.')
                result = {'sections': [{key: value for key, value in section.items()
                                        if key not in ('image', 'collision')}
                                       for section in report['sections']]}
                if args.target:
                    trace = replay.parse_trace(read_binary(args.replay, replay.MAX_TRACE)) if args.replay else None
                    result['gameplay'] = adapter.review_play(read_binary(args.target), trace)
                print(emit_json(result), end='')
            case 'replay':
                trace = replay.parse_trace(read_binary(args.trace, replay.MAX_TRACE))
                print(emit_json(replay.run(read_binary(args.rom), trace)), end='')
            case 'discover' | 'complete-stage':
                if args.rom.resolve() == args.output.resolve() or (
                        args.output.exists() and args.rom.exists() and args.output.samefile(args.rom)):
                    raise ForgeError('Choose a replay output path distinct from the input ROM.')
                binary = read_binary(args.rom)
                report = (discovery.run(binary, budget=args.budget, depth=args.depth) if args.action == 'discover'
                          else completion.run(binary, args.profile, budget=args.budget))
                trace = report.pop('replay')
                if trace is not None:
                    write_json(args.output, trace)
                    report.update(replay_path=str(args.output), route_frames=trace['frames'])
                print(emit_json(report), end='')
            case 'extend-chase':
                print(emit_json(chase.extend(args.output, args.stage)), end='')
            case 'extend-stallar':
                _, target, patch, report = stallar.build_extension(read_json(args.stage), read_binary(args.rom))
                args.output.mkdir(parents=True, exist_ok=True)
                (args.output / 'Stallar-Extended.nes').write_bytes(target)
                (args.output / 'Stallar-Extended.bps').write_bytes(patch)
                write_json(args.output / 'build.json', report)
                print(emit_json(report), end='')
            case 'extend-mitsume':
                _, target, patch, report = mitsume.build_extension(read_json(args.stage), read_binary(args.rom))
                args.output.mkdir(parents=True, exist_ok=True)
                (args.output / 'Mitsume-Extended.nes').write_bytes(target)
                (args.output / 'Mitsume-Extended.bps').write_bytes(patch)
                write_json(args.output / 'build.json', report)
                print(emit_json(report), end='')
            case 'extend-batman':
                output = args.output / 'Batman-Extended.nes'
                if output.resolve() == args.rom.resolve() or (output.exists() and output.samefile(args.rom)):
                    raise ForgeError('Choose an output directory that preserves the original ROM.')
                _, target, patch, report = batman.build_extension(read_json(args.stage), read_binary(args.rom))
                args.output.mkdir(parents=True, exist_ok=True)
                output.write_bytes(target)
                (args.output / 'Batman-Extended.bps').write_bytes(patch)
                write_json(args.output / 'build.json', report)
                print(emit_json(report), end='')
            case 'extend-mighty':
                target, patch, report = mighty_native.build(read_binary(args.rom), read_json(args.stage),
                                                            quick_play=args.quick_play)
                args.output.mkdir(parents=True, exist_ok=True)
                name = 'Breakwater-Quick-Play' if args.quick_play else 'Breakwater'
                (args.output / f'{name}.nes').write_bytes(target)
                (args.output / f'{name}.bps').write_bytes(patch)
                write_json(args.output / 'build.json', report)
            case 'prove-embedded':
                base, target, patch, baseline, extension, report = embedded.prove(read_json(args.stage), args.mesen, mapper=args.mapper)
                args.output.mkdir(parents=True, exist_ok=True)
                (args.output / 'Signal-Depot.nes').write_bytes(base)
                (args.output / 'Signal-Depot-Extended.nes').write_bytes(target)
                (args.output / 'Relay-Switchroom.bps').write_bytes(patch)
                write_json(args.output / 'original-replay.json', baseline)
                write_json(args.output / 'extension-replay.json', extension)
                write_json(args.output / 'proof.json', report)
                print(emit_json(report), end='')
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(1, f'streaksnes: {error}\n')


if __name__ == '__main__':
    cli()
