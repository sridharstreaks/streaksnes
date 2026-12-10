"""Loopback HTTP server for the studio and its stateless edit API."""

from base64 import b64decode, b64encode
import binascii
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import webbrowser

from . import adapters, ai, analysis_ai, art, bps, build, completion, fds, generation, host_analysis, ips, mesen, patches, prg, quality, replay, rom, terrain, tiled
from .project import ForgeError, apply_plan
from .resources import ROOT

ASSETS = {
    '/': ('index.html', 'text/html; charset=utf-8'),
    '/studio.css': ('studio.css', 'text/css; charset=utf-8'),
    '/studio.js': ('studio.js', 'text/javascript; charset=utf-8'),
    '/workbenches.js': ('workbenches.js', 'text/javascript; charset=utf-8'),
    '/chr-png.js': ('chr-png.js', 'text/javascript; charset=utf-8'),
    '/adapters.js': ('adapters.js', 'text/javascript; charset=utf-8'),
    '/recording.js': ('recording.js', 'text/javascript; charset=utf-8'),
    '/vendor/jsnes.js': ('vendor/jsnes.js', 'text/javascript; charset=utf-8'),
}
POST_LIMIT = 26 * 1024 * 1024
SAMPLE = ROOT / 'examples'


def load_example(name):
    return json.loads((SAMPLE / name).read_text(encoding='utf-8'))


def decode(data):
    if not isinstance(data, str):
        raise ForgeError('Expected base64 binary data.')
    return b64decode(data, validate=True)


def encode(data):
    return b64encode(data).decode('ascii')


def binary_edit_result(source, target, key='rom'):
    return {key: encode(target), 'patch': encode(bps.create(source, target)), 'ips': encode(ips.create(source, target))}


def handle(path, data):
    if path == '/api/build':
        binary = build.compile_project(data['project'])
        result = {'rom': encode(binary), 'cartridge': asdict(rom.inspect(binary))}
        if 'base' in data:
            base = decode(data['base'])
            rom.inspect(base)
            result['patch'] = encode(bps.create(base, binary))
        return result
    if path == '/api/reopen':
        return {'project': build.reopen(decode(data['rom']))}
    if path == '/api/plan':
        project = data['project']
        plan = data['plan'] if 'plan' in data else ai.propose(project, data['brief'])
        changed = apply_plan(project, plan)
        build.compile_project(changed)
        return {'project': changed, 'plan': plan}
    if path == '/api/inspect':
        binary = decode(data['rom'])
        if 'start' in data:
            return {'tiles': rom.read_tiles(binary, data['start'])}
        return {'cartridge': asdict(rom.inspect(binary)), 'tiles': rom.read_tiles(binary, 0)}
    if path == '/api/tiles':
        binary = decode(data['rom'])
        updated = rom.edit_tiles(binary, data['plan'])
        return binary_edit_result(binary, updated)
    if path == '/api/propose-tile':
        return {'plan': ai.propose_tile(decode(data['rom']), data['index'], data['brief'])}
    if path == '/api/patch':
        base = decode(data['rom'])
        updated, format_name = patches.apply(base, decode(data['patch']))
        if updated.startswith(b'NES\x1a'):
            return {'rom': encode(updated), 'cartridge': asdict(rom.inspect(updated)), 'format': format_name}
        return {'disk': encode(updated), 'image': asdict(fds.inspect(updated)), 'format': format_name}
    if path in ('/api/prg', '/api/explain-prg'):
        binary = decode(data['rom'])
        if data.get('mode') == 'trace':
            listing = prg.trace(binary, data.get('count', 512))
        else:
            log = decode(data['cdl']) if data.get('cdl') is not None else None
            listing = prg.disassemble(binary, data.get('offset', 0), data.get('count', 42), data.get('origin'), log)
        return {'explanation': analysis_ai.explain(listing, data['brief'])} if path == '/api/explain-prg' else listing
    if path == '/api/edit-prg':
        binary = decode(data['rom'])
        return binary_edit_result(binary, prg.edit(binary, data['plan']))
    if path == '/api/mesen-trace':
        return mesen.trace(decode(data['rom']), data['spec'])
    if path == '/api/scan-host':
        return host_analysis.scan(decode(data['rom']), data['trace'], first_frame=data.get('first_frame', 1),
                                  last_frame=data.get('last_frame'), watches=data.get('watches', []))
    if path == '/api/find-terrain':
        return terrain.find(decode(data['rom']), data['trace'])
    if path == '/api/verify-terrain':
        return terrain.verify(decode(data['rom']), data['trace'], data['plan'])
    if path == '/api/audit-replay':
        binary = decode(data['rom'])
        options = {'first_frame': data.get('first_frame', 1), 'last_frame': data.get('last_frame'), 'tiled': data.get('map')}
        if 'movie' in data:
            return quality.audit_movie(binary, decode(data['movie']), data.get('movie_format'),
                                       checks=data.get('checkpoints'), **options)
        return quality.audit(binary, data['trace'], **options)
    if path == '/api/compare-audits':
        return quality.compare(data['candidate'], data['baselines'])
    if path == '/api/read-chr':
        return {'chr': encode(rom.raw_chr(decode(data['rom']), data['start'], data['count']))}
    if path == '/api/write-chr':
        binary = decode(data['rom'])
        target = rom.replace_chr(binary, data['start'], decode(data['chr']), data['source_sha256'])
        return binary_edit_result(binary, target)
    if path == '/api/import-chr':
        palette = art.parse_palette(decode(data['palette'])) if data.get('palette') else None
        converted = art.png_to_chr(decode(data['png']), data['slots'], palette)
        return {'chr': encode(converted), 'tiles': len(converted) // 16}
    if path == '/api/import-tiled':
        return {'project': tiled.import_map(data['map'], data.get('legend'), layer=data.get('layer'),
                                            title=data.get('title'), theme=data.get('theme'))}
    if path == '/api/export-tiled':
        return {'map': tiled.export_map(data['project'], data.get('legend'))}
    if path == '/api/inspect-fds':
        return {'image': asdict(fds.inspect(decode(data['disk'])))}
    if path == '/api/extract-fds':
        return {'file': encode(fds.extract(decode(data['disk']), data['side'], data['index']))}
    if path == '/api/replace-fds':
        binary = decode(data['disk'])
        updated = fds.replace(binary, data['side'], data['index'], decode(data['file']), data['source_sha256'])
        return binary_edit_result(binary, updated, 'disk')
    if path == '/api/identify-adapter':
        return adapters.identify(decode(data['rom']))
    if path == '/api/open-game':
        binary = decode(data['rom'])
        cartridge = rom.inspect(binary)
        match = adapters.identify(binary)
        project = None
        if not match['adapter']:
            try:
                project = build.reopen(binary)
            except ForgeError:
                pass
        return {'cartridge': asdict(cartridge), 'match': match, 'project': project}
    if path == '/api/game-example':
        adapter = adapters.get(data['adapter'])
        if adapter.describe().get('rom_required'):
            raise ForgeError('Open the original ROM to use this game.')
        return {'rom': encode(adapter.proof_binary('base'))}
    if path == '/api/game-test':
        return completion.run(decode(data['rom']), 'signal')
    if path == '/api/expansion-prompt':
        return generation.prompt(decode(data['rom']), data['brief'])
    if path == '/api/generate-expansion':
        stage, base, target, patch, report, tested = generation.generate(decode(data['rom']), data['brief'])
        adapter = adapters.get(adapters.identify(base)['adapter'])
        return {'stage': stage, 'base': encode(base), 'rom': encode(target), 'patch': encode(patch), 'report': report,
                'preview': adapter.preview_plan(report['target_sha256'], stage=stage), 'completion_available': True,
                'verification': tested, 'tiled_map': adapter.tiled_map(stage) if hasattr(adapter, 'tiled_map') else None}
    if path == '/api/adapter-stage':
        return {'stage': adapters.get(data['adapter']).validate(data['stage'])}
    if path in ('/api/adapter-stage-prompt', '/api/adapter-propose-stage'):
        adapter = adapters.get(data['adapter'])
        if not adapter.describe().get('planning_brief'):
            raise ForgeError('Stage drafting is unavailable for this game.')
        if path == '/api/adapter-stage-prompt':
            messages = ai.stage_prompt(adapter, data['brief'])
            return {'prompt': '\n\n'.join(message['content'] for message in messages)}
        return {'stage': ai.propose_stage(adapter, data['brief'])}
    if path in ('/api/adapter-map-review', '/api/adapter-play-review'):
        adapter = adapters.get(data['adapter'])
        if not adapter.describe().get('stage_review'):
            raise ForgeError('Stage review is unavailable for this adapter.')
        binary = decode(data['rom'])
        if path == '/api/adapter-map-review':
            return {'review': adapter.review_map(data['stage'], binary)}
        return adapter.review_play(binary, data.get('trace'))
    if path == '/api/adapter-complete':
        adapter = adapters.get(data['adapter'])
        profile = adapter.describe().get('completion_profile')
        if not profile:
            raise ForgeError('Completion search is unavailable for this adapter.')
        return completion.run(decode(data['rom']), profile)
    if path == '/api/adapter-build':
        adapter = adapters.get(data['adapter'])
        description = adapter.describe()
        stage = data['stage']
        if description.get('rom_required'):
            base, target, patch, report = adapter.build_extension(stage, decode(data['rom']))
            result = {'base': encode(base), 'rom': encode(target), 'patch': encode(patch), 'report': report,
                      'preview': adapter.preview_plan(report['target_sha256'], stage=stage)}
            if description.get('stage_review'):
                result['review'] = adapter.review_map(stage, base)
                result['review_replay_available'] = adapter.has_review_replay(report['target_sha256'])
            if description.get('completion_profile'):
                result['completion_available'] = adapter.supports_completion(stage)
            return result
        base, target, patch, report = adapter.build_extension(stage)
        return {'base': encode(base), 'rom': encode(target), 'patch': encode(patch), 'report': report,
                'recording': adapter.recording_plan(stage, report)}
    if path == '/api/adapter-preview':
        adapter = adapters.get(data['adapter'])
        if adapter.describe().get('rom_required'):
            raise ForgeError('Build the extension to preview it.')
        binary, result = adapter.preview_stage(data['variant'], data['stage'])
        return {'rom': encode(binary), **result}
    if path == '/api/adapter-verify':
        binary = decode(data['rom']) if data.get('rom') is not None else None
        return adapters.verify(adapters.get(data['adapter']), binary)
    if path == '/api/replay':
        return replay.run(decode(data['rom']), data['trace'])
    if path == '/api/replay-preview':
        trace = data['trace']
        if not isinstance(trace, dict) or type(trace.get('frames')) is not int:
            raise ForgeError('Expected a replay prefix ending on a checkpoint.')
        return replay.run(decode(data['rom']), trace, stop_at=trace['frames'])
    raise LookupError


class StudioHandler(BaseHTTPRequestHandler):
    def send_body(self, status, body, mime):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; connect-src 'self'; style-src 'self'; img-src 'self' blob: data:; "
                         "object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def reply(self, value, status=200):
        self.send_body(status, json.dumps(value).encode(), 'application/json; charset=utf-8')

    def allowed(self):
        port = self.server.server_port
        return {f'127.0.0.1:{port}', f'localhost:{port}'}

    def do_GET(self):
        if self.headers.get('Host') not in self.allowed():
            self.reply({'error': 'Open the studio at its loopback address.'}, 403)
            return
        if self.path == '/api/demo':
            self.reply({'project': load_example('signal-below.json'), 'plan': load_example('extend-signal.json'),
                        'ai': bool(os.getenv('OPENAI_API_KEY') and ai.configured_model())})
        elif self.path == '/api/demo-fds':
            self.reply({'disk': encode((SAMPLE / 'cartridges' / 'forge-data-demo.fds').read_bytes())})
        elif self.path == '/api/game-demo':
            self.reply({'rom': encode((SAMPLE / 'cartridges' / 'signal-below.nes').read_bytes())})
        elif self.path == '/api/adapters':
            self.reply({'adapters': adapters.catalog()})
        elif self.path in ASSETS:
            filename, mime = ASSETS[self.path]
            self.send_body(200, (ROOT / 'web' / filename).read_bytes(), mime)
        else:
            self.reply({'error': 'Route not found.'}, 404)

    def do_POST(self):
        host = self.headers.get('Host')
        origin = self.headers.get('Origin')
        if host not in self.allowed() or (origin and origin != f'http://{host}'):
            self.reply({'error': 'Request must come from the local studio.'}, 403)
            return
        if self.headers.get_content_type() != 'application/json':
            self.reply({'error': 'Use application/json.'}, 415)
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 1 <= size <= POST_LIMIT:
                self.reply({'error': 'Request exceeds the size limit or is empty.'}, 413)
                return
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ForgeError('Expected a JSON object.')
            self.reply(handle(self.path, data))
        except KeyError as error:
            self.reply({'error': f'Missing field {error.args[0]}.'}, 400)
        except LookupError:
            self.reply({'error': 'Route not found.'}, 404)
        except (ForgeError, ValueError, binascii.Error, RecursionError) as error:
            self.reply({'error': str(error)}, 400)


def serve(port, open_browser=False):
    with ThreadingHTTPServer(('127.0.0.1', port), StudioHandler) as server:
        url = f'http://127.0.0.1:{server.server_port}/'
        print(f'streaksnes Studio running at {url}', flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
