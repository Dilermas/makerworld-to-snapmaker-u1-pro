#!/usr/bin/env python3
"""Gera assets/sn a partir do Snapmaker Orca instalado.

    python3 tools/gerar_perfis.py

Em vez de ler os JSON de perfil direto (o fatiador ajusta varios valores ao
carregar), o script pede ao proprio Snapmaker Orca, pela linha de comando,
para gravar um projeto novo com cada combinacao de impressora + processo +
filamento. O que sai em assets/sn e o que o fatiador grava num projeto sem
nenhuma alteracao, ja no formato que a janela do programa usa.

Rode de novo sempre que o Snapmaker Orca for atualizado.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor

MODEL = 'Snapmaker U1'
HEADS = 4

# chaves de estado do projeto (o conversor monta; nao sao "perfil")
STATE_KEYS = {
    'different_settings_to_system', 'inherits_group', 'print_settings_id',
    'printer_settings_id', 'filament_settings_id', 'filament_colour',
    'filament_ids', 'name', 'from', 'version', 'print_compatible_printers',
    'filament_multi_colors', 'compatible_machine_expression_group',
    'flush_volumes_matrix', 'flush_volumes_vector',
}

# Diferencas entre o que a linha de comando grava e o que a janela grava
# (comparacao com projetos salvos pela janela do Snapmaker Orca 2.4.2).
CLI_ONLY = {'compatible_process_expression_group', 'compatible_printers_condition'}
GUI_MACHINE_EXTRA = {
    'bbl_use_printhost': '0', 'pellet_modded_printer': '0',
    'printhost_authorization_type': 'key', 'printhost_ssl_ignore_revoke': '0',
    'thumbnails_format': 'PNG', 'upward_compatible_machine': [],
}
# a linha de comando grava um valor so; a janela grava um por filamento
PER_FILAMENT_EXTRA = [
    'cooling_perimeter_transition_distance', 'cooling_slowdown_logic',
    'filament_adhesiveness_category', 'filament_colour_mode', 'filament_flow_step_size',
    'filament_tower_interface_pre_extrusion_dist', 'filament_tower_interface_pre_extrusion_length',
    'filament_tower_interface_print_temp', 'filament_volume_type',
    'overhang_threshold_participating_cooling',
]
# Filamento com duas variantes de fluxo (bico padrao / alto fluxo): a janela
# grava nestas chaves um valor por variante; a linha de comando so o primeiro.
# Lista tirada de um projeto salvo pela janela com Snapmaker PLA Matte.
VARIANT_KEYS = [
    'additional_cooling_fan_speed', 'enable_pressure_advance', 'fan_max_speed', 'fan_min_speed',
    'filament_deretraction_speed', 'filament_flow_ratio', 'filament_flow_support',
    'filament_max_volumetric_speed', 'filament_minimal_purge_on_wipe_tower',
    'filament_multitool_ramming', 'filament_multitool_ramming_flow', 'filament_multitool_ramming_volume',
    'filament_retract_length_toolchange', 'filament_retraction_length', 'filament_retraction_speed',
    'filament_wipe_distance', 'filament_z_hop_types', 'nozzle_temperature',
    'nozzle_temperature_initial_layer', 'pressure_advance',
]
# Processo com duas variantes de fluxo (process_flow_support): a janela grava
# nestas chaves um valor por variante. Lista tirada de um projeto salvo pela
# janela com o processo 0.20mm Standard.
PROCESS_VARIANT_KEYS = [
    'accel_to_decel_enable', 'accel_to_decel_factor', 'bridge_acceleration', 'bridge_speed',
    'default_acceleration', 'default_jerk', 'default_junction_deviation', 'enable_overhang_speed',
    'extrusion_rate_smoothing_external_perimeter_only', 'gap_infill_speed', 'infill_jerk',
    'initial_layer_acceleration', 'initial_layer_infill_speed', 'initial_layer_jerk',
    'initial_layer_speed', 'initial_layer_travel_speed', 'inner_wall_acceleration', 'inner_wall_jerk',
    'inner_wall_speed', 'internal_bridge_speed', 'internal_solid_infill_acceleration',
    'internal_solid_infill_speed', 'ironing_speed', 'max_volumetric_extrusion_rate_slope',
    'max_volumetric_extrusion_rate_slope_segment_length', 'outer_wall_acceleration', 'outer_wall_jerk',
    'outer_wall_speed', 'overhang_1_4_speed', 'overhang_2_4_speed', 'overhang_3_4_speed',
    'overhang_4_4_speed', 'overhang_totally_speed', 'slow_down_layers',
    'slowdown_for_curled_perimeters', 'small_perimeter_speed', 'small_perimeter_threshold',
    'sparse_infill_acceleration', 'sparse_infill_speed', 'support_interface_speed', 'support_speed',
    'top_surface_acceleration', 'top_surface_jerk', 'top_surface_speed', 'travel_acceleration',
    'travel_jerk', 'travel_short_distance_acceleration', 'travel_speed',
]
# a linha de comando grava um valor so; a janela grava um por cabeca
PER_HEAD_EXTRA = ['nozzle_volume_type']

CUBE = [(0, 0, 0), (20, 0, 0), (20, 20, 0), (0, 20, 0), (0, 0, 20), (20, 0, 20), (20, 20, 20), (0, 20, 20)]
FACES = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
         (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]


def find_install():
    exe = [
        '/Applications/Snapmaker Orca.app/Contents/MacOS/Snapmaker_Orca',
        os.path.expandvars(r'%ProgramFiles%\Snapmaker_Orca\snapmaker-orca.exe'),
    ]
    prof = [
        '/Applications/Snapmaker Orca.app/Contents/Resources/profiles',
        os.path.expandvars(r'%ProgramFiles%\Snapmaker_Orca\resources\profiles'),
    ]
    return next((e for e in exe if os.path.isfile(e)), exe[0]), next((p for p in prof if os.path.isdir(p)), prof[0])


def slug(name):
    return re.sub(r'[^A-Za-z0-9.+-]+', '_', name).strip('_') + '.json'


def load(path):
    with open(path, encoding='utf-8-sig') as fh:
        return json.load(fh)


def dump(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.write('\n')


def first(v):
    return v[0] if isinstance(v, list) and v else v


class Slicer:
    def __init__(self, exe, work):
        self.exe, self.work, self.n, self.lock = exe, work, 0, threading.Lock()
        self.stl = os.path.join(work, 'cubo.stl')
        with open(self.stl, 'w') as o:
            o.write('solid c\n')
            for face in FACES:
                o.write('facet normal 0 0 0\nouter loop\n')
                for i in face:
                    o.write('vertex %d %d %d\n' % CUBE[i])
                o.write('endloop\nendfacet\n')
            o.write('endsolid c\n')

    def project(self, machine, process, filaments):
        """Projeto novo gravado pelo fatiador com estes perfis."""
        with self.lock:
            self.n += 1
            out = os.path.join(self.work, f'p{self.n}.3mf')
        cmd = [self.exe, '--debug', '1', '--datadir', os.path.join(self.work, 'data'),
               '--load-settings', f'{machine};{process}',
               '--load-filaments', ';'.join(filaments),
               '--export-3mf', out, self.stl]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if not os.path.isfile(out):
            sys.exit(f'O fatiador nao gerou o projeto ({os.path.basename(process)}):\n{r.stdout[-800:]}{r.stderr[-800:]}')
        with zipfile.ZipFile(out) as z:
            settings = json.loads(z.read('Metadata/project_settings.config'))
            model = z.read('3D/3dmodel.model')[:2000].decode('utf-8', 'ignore')
        os.remove(out)
        return settings, model


def main():
    exe, profiles = find_install()
    ap = argparse.ArgumentParser()
    ap.add_argument('--fatiador', default=exe)
    ap.add_argument('--perfis', default=profiles)
    ap.add_argument('--saida', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'sn'))
    args = ap.parse_args()

    vendor_index = load(os.path.join(args.perfis, 'Snapmaker.json'))
    out = os.path.abspath(args.saida)
    work = tempfile.mkdtemp(prefix='sn-perfis-')
    slicer = Slicer(args.fatiador, work)

    # Copia dos perfis: alguns filamentos trazem "from": "Snapmaker"/"System",
    # que a linha de comando recusa (a janela aceita).
    vendor = os.path.join(work, 'Snapmaker')
    shutil.copytree(os.path.join(args.perfis, 'Snapmaker'), vendor,
                    ignore=shutil.ignore_patterns('*.png', '*.stl', '*.svg', '*.step', '*.STEP'))
    by_name = {'machine': {}, 'process': {}, 'filament': {}}
    for kind in by_name:
        for name in os.listdir(os.path.join(vendor, kind)):
            if not name.endswith('.json'):
                continue
            path = os.path.join(vendor, kind, name)
            try:
                d = load(path)
            except ValueError:
                continue
            if d.get('from') not in (None, 'system'):
                d['from'] = 'system'
                with open(path, 'w', encoding='utf-8') as fh:
                    json.dump(d, fh, ensure_ascii=False, indent=4)
            if 'name' in d:
                by_name[kind][d['name']] = (path, d)

    missing_parents = set()

    def resolved(kind, name):
        """Perfil com a heranca resolvida."""
        if name not in by_name[kind]:
            missing_parents.add(name)
            return {}
        d = by_name[kind][name][1]
        res = dict(resolved(kind, d['inherits'])) if d.get('inherits') else {}
        res.update(d)
        return res

    # A linha de comando nao resolve "inherits" (so aplica o que esta escrito no
    # proprio arquivo), entao cada perfil e entregue a ela ja com a heranca
    # resolvida.
    flat_dir = os.path.join(work, 'flat')

    def flat_file(kind, name):
        path = os.path.join(flat_dir, kind, slug(name))
        if not os.path.isfile(path):
            d = dict(resolved(kind, name))
            d.pop('inherits', None)
            d['from'] = 'system'
            d['instantiation'] = 'true'
            dump(path, d)
        return path

    raw_machines = sorted(
        (flat_file('machine', d['name']), d) for p, d in by_name['machine'].values()
        if re.fullmatch(re.escape(MODEL) + r' \([0-9.]+ nozzle\)', d['name']))
    raw_processes = sorted(
        (flat_file('process', d['name']), d) for p, d in by_name['process'].values()
        if f'@{MODEL} (' in d['name'] and d.get('instantiation') == 'true')
    raw_filaments = sorted(
        (flat_file('filament', d['name']), d) for p, d in by_name['filament'].values()
        if '@U1 ' in d['name'] and d.get('instantiation') == 'true')
    if not raw_machines:
        sys.exit(f'Nenhum perfil da {MODEL} em {vendor}')

    def compat(d, kind):
        return resolved(kind, d['name']).get('compatible_printers') or []

    def pick_default_process(wanted, items):
        # o perfil da impressora cita nomes antigos ("0.10 Standard @..."): procura
        # o nome atual, o que foi renomeado a partir dele ou o Standard mais proximo
        names = [d['name'] for _, d in items]
        if wanted in names:
            return wanted
        for _, d in items:
            if wanted in str(d.get('renamed_from', '')).split(';'):
                return d['name']
        mm = re.match(r'([0-9.]+)', wanted or '')
        target = float(mm.group(1)) if mm else 0.2
        std = [n for n in names if ' Standard @' in n] or names
        return min(std, key=lambda n: abs(float(re.match(r'([0-9.]+)', n).group(1)) - target))

    def path_of(items, name):
        return next(p for p, d in items if d['name'] == name)

    machine_profile_keys = set()
    for _, d in raw_machines:
        machine_profile_keys |= set(resolved('machine', d['name']))

    # ---- quais listas tem uma posicao por filamento
    m0_path, m0 = next((p, d) for p, d in raw_machines if d.get('printer_variant') == '0.4')
    m0r = resolved('machine', m0['name'])
    p0 = path_of(raw_processes, pick_default_process(m0r['default_print_profile'], raw_processes))
    compat0 = [p for p, d in raw_filaments if m0['name'] in compat(d, 'filament')]
    one, model_xml = slicer.project(m0_path, p0, compat0[:1])
    three, _ = slicer.project(m0_path, p0, compat0[:3])
    per_filament = sorted(
        k for k in one
        if k not in STATE_KEYS and k not in CLI_ONLY and isinstance(one[k], list) and isinstance(three.get(k), list)
        and len(one[k]) == 1 and len(three[k]) == 3)
    extra = [k for k in PER_FILAMENT_EXTRA if k not in per_filament]
    for k in extra:
        if not (isinstance(one.get(k), list) and len(one[k]) == 1 and len(three[k]) == 1):
            sys.exit(f'Formato inesperado na linha de comando: {k} = {one.get(k)!r}')
    per_filament_all = sorted(set(per_filament) | set(extra))
    per_filament_set = set(per_filament_all)

    machines, processes, filaments = [], [], []
    omitted = set()
    machine_keys, process_keys = set(), set()
    if os.path.isdir(out):
        shutil.rmtree(out)

    for m_path, m in raw_machines:
        name = m['name']
        mr = resolved('machine', name)
        nozzle = str(first(mr.get('nozzle_diameter')))
        default_filament = first(mr.get('default_filament_profile'))
        m_filaments = [(p, d) for p, d in raw_filaments if name in compat(d, 'filament')]
        m_processes = [(p, d) for p, d in raw_processes if name in compat(d, 'process')]
        default_process = pick_default_process(mr.get('default_print_profile'), m_processes)
        f_default = path_of(m_filaments, default_filament)

        # filamentos: um projeto para cada um (com varios de uma vez a linha de
        # comando grava listas de tamanhos diferentes)
        p_default = path_of(m_processes, default_process)
        with ThreadPoolExecutor(max_workers=6) as pool:
            projects = list(pool.map(lambda item: slicer.project(m_path, p_default, [item[0]])[0], m_filaments))
        for (_, d), s in zip(m_filaments, projects):
            i = 0
            if s['filament_settings_id'] != [d['name']]:
                sys.exit(f"Filamento inesperado: {s['filament_settings_id']} != {d['name']}")
            fr = resolved('filament', d['name'])
            flat = {}
            for k in per_filament:
                v = s.get(k)
                if v is None:
                    # a linha de comando omite chaves que o perfil nao define
                    if k in fr:
                        v = [str(first(fr[k]))]
                    elif k.startswith('filament_') and isinstance(one.get(k[len('filament_'):]), list):
                        v = ['nil']               # sobreposicao de retracao nao usada
                    else:
                        v = one[k]
                    omitted.add(k)
                if not isinstance(v, list) or not v:
                    sys.exit(f'Lista por filamento inesperada: {k} em {d["name"]}')
                if len(v) != 1:
                    sys.exit(f'Lista por filamento com mais de um valor: {k} em {d["name"]}')
                flat[k] = v[0]
            for k in extra:
                # valor do perfil quando ele define; senao o padrao do programa
                flat[k] = str(first(fr[k])) if k in fr else s[k][0]
            # quantas variantes o filamento tem (a janela grava esse numero aqui)
            support = fr.get('filament_flow_support') or ['standard']
            support = support if isinstance(support, list) else [support]
            variants = len(support)
            if variants > 1:
                for k in VARIANT_KEYS:
                    own = fr.get(k)
                    if isinstance(own, list) and len(own) == variants:
                        # primeiro valor como a linha de comando normalizou
                        flat[k] = [flat[k]] + [str(x) for x in own[1:]]
                    else:
                        flat[k] = [flat[k]] * variants
                    if k not in per_filament_set:
                        sys.exit(f'Chave de variante fora das chaves por filamento: {k}')
            flat['filament_flow_step_size'] = str(variants)
            rel = 'filament/' + slug(d['name'])
            dump(os.path.join(out, rel), flat)
            filaments.append({
                'name': d['name'], 'base': d['name'].split(' @')[0],
                'type': str(flat.get('filament_type', '')),
                'vendor': str(flat.get('filament_vendor', '')),
                'filamentId': str(d.get('setting_id', '')),      # a janela grava o setting_id aqui
                'variants': variants,
                'compatiblePrinters': [name], 'file': rel,
            })

        # processos (e a maquina, tirada do projeto com o processo padrao)
        for p_path, d in m_processes:
            s, _ = slicer.project(m_path, p_path, [f_default])
            mk = {k for k in s if k in machine_profile_keys and k not in STATE_KEYS
                  and k not in per_filament_set and k not in CLI_ONLY}
            mk |= {k for k in PER_HEAD_EXTRA if k in s}
            flat = {k: v for k, v in s.items()
                    if k not in mk and k not in STATE_KEYS and k not in per_filament_set and k not in CLI_ONLY}
            n_var = len(flat.get('process_flow_support') or ['standard'])
            for k in PROCESS_VARIANT_KEYS:
                v = flat.get(k)
                if n_var > 1 and isinstance(v, list) and len(v) == 1:
                    flat[k] = v * n_var
                elif not isinstance(v, list) or (len(v) != n_var and len(v) != 2):
                    sys.exit(f'Chave de variante inesperada no processo {d["name"]}: {k} = {v}')
            process_keys |= set(flat)
            rel = 'process/' + slug(d['name'])
            dump(os.path.join(out, rel), flat)
            processes.append({
                'name': d['name'], 'layerHeight': str(s.get('layer_height')),
                'standard': ' Standard @' in d['name'],
                'compatiblePrinters': [name], 'file': rel,
            })
            if d['name'] == default_process:
                flat_m = {k: s[k] for k in s if k in mk}
                for k in PER_HEAD_EXTRA:
                    if k in flat_m:
                        flat_m[k] = [first(flat_m[k])] * HEADS
                for k, v in GUI_MACHINE_EXTRA.items():
                    flat_m.setdefault(k, v)
                machine_keys |= set(flat_m)
                rel_m = 'machine/' + slug(name)
                dump(os.path.join(out, rel_m), flat_m)
                machines.append({
                    'name': name, 'model': MODEL, 'nozzle': nozzle, 'file': rel_m,
                    'printableArea': s.get('printable_area'),
                    'printableHeight': s.get('printable_height'),
                    'defaultProcess': default_process,
                    'defaultFilament': default_filament,
                    'defaultBedType': mr.get('default_bed_type') or s.get('curr_bed_type'),
                })

    app = (re.search(r'name="Application">([^<]*)', model_xml) or [None, ''])[1]
    index = {
        'generatedFrom': {
            'slicer': 'Snapmaker Orca',
            'profilesVersion': vendor_index.get('version'),
            'application': app,
            'projectVersion': one.get('version'),
            'orcaSlicerVersion': one.get('version'),
        },
        'machines': machines,
        'processes': processes,
        'filaments': filaments,
        'keys': {
            'machine': sorted(machine_keys),
            'process': sorted(process_keys - machine_keys),
            'filament': per_filament_all,
            'filamentVariant': VARIANT_KEYS,
            'projectOrder': sorted((set(one.keys()) - CLI_ONLY) | set(GUI_MACHINE_EXTRA) | STATE_KEYS),
        },
    }
    dump(os.path.join(out, 'index.json'), index)
    shutil.rmtree(work, ignore_errors=True)

    print('chaves omitidas pela linha de comando em algum filamento:', ', '.join(sorted(omitted)) or '-')
    if missing_parents:
        print('perfis-pai nao encontrados:', ', '.join(sorted(missing_parents)))
    print('uma posicao so na linha de comando (repetida por filamento):', ', '.join(extra) or '-')
    print(index['generatedFrom'])
    print(f"maquinas {len(machines)} | processos {len(processes)} | filamentos {len(filaments)} | projetos gerados {slicer.n}")
    print(f"chaves: maquina {len(machine_keys)}, processo {len(process_keys - machine_keys)}, por filamento {len(per_filament_all)}")


if __name__ == '__main__':
    main()
