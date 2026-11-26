// Demo world for the mock API: six cameras in Satpayev and Zhezkazgan (Ulytau region, plate
// region code 20), their zones, and seeded plates, users and alert setup. Illustrative data only.
import type {
  AlertChannel, AlertRule, BodyType, Camera, Colour, PlateEntry, Preset, Pt, Settings, Tariff, User,
  VehicleClass, Zone,
} from './types'
import type { SceneKind } from './frames'

export const presets: Preset[] = [
  { key: 'hikvision', label: 'Hikvision', url_template: 'rtsp://{username}:{password}@{ip}:{port}/Streaming/Channels/{channel}01', fields: ['ip', 'port', 'username', 'password', 'channel'] },
  { key: 'dahua', label: 'Dahua', url_template: 'rtsp://{username}:{password}@{ip}:{port}/cam/realmonitor?channel={channel}&subtype=0', fields: ['ip', 'port', 'username', 'password', 'channel'] },
  { key: 'uniview', label: 'Uniview', url_template: 'rtsp://{username}:{password}@{ip}:{port}/unicast/c{channel}/s0/live', fields: ['ip', 'port', 'username', 'password', 'channel'] },
  { key: 'ezviz', label: 'Ezviz', url_template: 'rtsp://{username}:{password}@{ip}:{port}/h264/ch{channel}/main/av_stream', fields: ['ip', 'port', 'username', 'password', 'channel'] },
]

const online = (fps: number, latency: number) => ({ state: 'online' as const, fps, latency_ms: latency, last_frame_ts: 0, error: null })

export interface CameraSeed {
  camera: Camera
  scene: SceneKind
}

export function seedCameras(): CameraSeed[] {
  const base = {
    username: 'admin', password: '***', channel: 1, enabled: true, fps_cap: 8, infer_size: 640, source_type: 'rtsp' as const,
  }
  return [
    {
      scene: 'street',
      camera: { ...base, id: 1, name: 'Сәтпаев даңғ. / Абай көш.', location: 'Сәтпаев қ., Қ. Сәтпаев даңғылы 42', group: 'Сәтпаев · көшелер', preset: 'hikvision', url: 'rtsp://admin:***@10.20.1.11:554/Streaming/Channels/101', modules: ['yellow_line'], health: online(7.9, 118) },
    },
    {
      scene: 'busstop',
      camera: { ...base, id: 2, name: '«Орталық базар» аялдамасы', location: 'Сәтпаев қ., Абай көшесі 17', group: 'Сәтпаев · көшелер', preset: 'dahua', url: 'rtsp://admin:***@10.20.1.12:554/cam/realmonitor?channel=1&subtype=0', modules: ['yellow_line'], health: online(7.6, 134) },
    },
    {
      scene: 'street',
      camera: { ...base, id: 3, name: 'Алашахан даңғ. / Бейбітшілік', location: 'Жезқазған қ., Алашахан даңғылы 28', group: 'Жезқазған · көшелер', preset: 'uniview', url: 'rtsp://admin:***@10.30.2.21:554/unicast/c1/s0/live', modules: ['yellow_line', 'parking'], health: online(6.8, 162) },
    },
    {
      scene: 'lot',
      camera: { ...base, id: 4, name: 'Әкімдік алдындағы тұрақ', location: 'Сәтпаев қ., Қ. Сәтпаев даңғылы 98', group: 'Тұрақ · Әкімдік', preset: 'hikvision', url: 'rtsp://admin:***@10.20.3.31:554/Streaming/Channels/101', modules: ['parking'], fps_cap: 5, health: online(5.0, 96) },
    },
    {
      scene: 'lot',
      camera: { ...base, id: 5, name: '«Гүлдер» СОО тұрағы', location: 'Жезқазған қ., Ғ. Мүсірепов көшесі 5', group: 'Тұрақ · «Гүлдер»', preset: 'ezviz', url: 'rtsp://admin:***@10.30.4.41:554/h264/ch1/main/av_stream', modules: ['parking'], fps_cap: 5, health: { state: 'connecting', fps: 0, latency_ms: 0, last_frame_ts: 0, error: 'RTSP timeout, attempt 3' } },
    },
    {
      scene: 'street',
      camera: { ...base, id: 6, name: 'Желтоқсан көш. / Сейфуллин', location: 'Жезқазған қ., Желтоқсан көшесі 11', group: 'Жезқазған · көшелер', preset: 'dahua', url: 'rtsp://admin:***@10.30.2.26:554/cam/realmonitor?channel=1&subtype=0', modules: ['yellow_line'], health: { state: 'offline', fps: 0, latency_ms: 0, last_frame_ts: 0, error: 'No route to host' } },
    },
  ]
}

let zid = 100
function z(camera_id: number, kind: Zone['kind'], label: string, polygon: Pt[], params: Record<string, unknown> = {}): Zone {
  return { id: ++zid, camera_id, kind, label, polygon, params }
}

/** Near kerb on street scenes runs from (0,700) to (1280,640). */
function kerbY(x: number): number {
  return 700 - (60 * x) / 1280
}
function kerbStrip(x1: number, x2: number, depth = 84): Pt[] {
  return [[x1, kerbY(x1) - depth - 4], [x2, kerbY(x2) - depth - 4], [x2, kerbY(x2) - 4], [x1, kerbY(x1) - 4]]
}

function lotRow(camera_id: number, prefix: string, n: number, x0: number, w: number, yTop: number, yBot: number, skew: number, tags: Record<number, string>): Zone[] {
  const out: Zone[] = []
  for (let i = 0; i < n; i++) {
    const xa = x0 + i * w
    out.push(z(camera_id, 'space', `${prefix}-${String(i + 1).padStart(2, '0')}`, [
      [xa + skew, yTop], [xa + w + skew, yTop], [xa + w, yBot], [xa, yBot],
    ], { tag: tags[i + 1] ?? 'regular' }))
  }
  return out
}

export function seedZones(): Zone[] {
  return [
    z(1, 'yellow_1_4', '1.4 · Абай бұрышы', kerbStrip(40, 572), { grace_s: 60 }),
    z(1, 'yellow_1_10', '1.10 · дүкен алды', kerbStrip(660, 1240), { grace_s: 300 }),
    z(1, 'boundary', 'Талдау аймағы', [[0, 320], [1280, 290], [1280, 660], [0, 712]]),
    z(2, 'yellow_1_17', '1.17 · аялдама', kerbStrip(300, 980, 96), { grace_s: 30 }),
    z(2, 'yellow_1_4', '1.4 · аялдамадан кейін', kerbStrip(1010, 1270), { grace_s: 60 }),
    z(3, 'yellow_1_10', '1.10 · мектеп алды', kerbStrip(60, 600), { grace_s: 300 }),
    ...[0, 1, 2, 3].map((i) => z(3, 'space', `P-0${i + 1}`, kerbStrip(680 + i * 145, 680 + (i + 1) * 145, 96), { tag: i === 0 ? 'disabled' : 'regular' })),
    ...lotRow(4, 'A', 8, 50, 146, 190, 370, 18, { 1: 'disabled', 8: 'ev' }),
    ...lotRow(4, 'B', 8, 30, 152, 470, 690, 10, { 1: 'reserved' }),
    z(4, 'gate', 'Кіреберіс', [[1180, 400], [1270, 462]], { direction: 'in', in_side: 'left' }),
    ...lotRow(5, 'G', 6, 80, 190, 300, 560, 20, { 6: 'disabled' }),
    z(6, 'yellow_1_4', '1.4 · бағдаршам алды', kerbStrip(120, 900), { grace_s: 60 }),
  ]
}

export interface SeedCar {
  plate: string
  cls: VehicleClass
  body: BodyType
  colour: Colour
}

/** A pool of local-looking vehicles. Region 20 is Ulytau; a few visitors from 01 (Astana) and 02 (Almaty). */
export const carPool: SeedCar[] = [
  { plate: '123ABC02', cls: 'car', body: 'sedan', colour: 'white' },
  { plate: '777KZA01', cls: 'car', body: 'suv', colour: 'black' },
  { plate: '512HKM20', cls: 'car', body: 'crossover', colour: 'red' },
  { plate: '318ABT20', cls: 'car', body: 'sedan', colour: 'silver' },
  { plate: '909XZA20', cls: 'car', body: 'hatchback', colour: 'blue' },
  { plate: '045HMA20', cls: 'car', body: 'sedan', colour: 'grey' },
  { plate: '218KTP20', cls: 'car', body: 'minivan', colour: 'white' },
  { plate: '630BEX20', cls: 'car', body: 'pickup', colour: 'green' },
  { plate: '901AOK20', cls: 'car', body: 'suv', colour: 'white' },
  { plate: '114MMX20', cls: 'car', body: 'sedan', colour: 'black' },
  { plate: '387CXP20', cls: 'car', body: 'hatchback', colour: 'red' },
  { plate: '552TTA20', cls: 'car', body: 'crossover', colour: 'beige' },
  { plate: '760KEA03', cls: 'car', body: 'sedan', colour: 'blue' },
  { plate: '208POM20', cls: 'truck', body: 'van', colour: 'white' },
  { plate: '471BZT20', cls: 'car', body: 'sedan', colour: 'silver' },
  { plate: '333TAX20', cls: 'car', body: 'sedan', colour: 'yellow' },
  { plate: '688EHH20', cls: 'car', body: 'suv', colour: 'grey' },
  { plate: '095KMA20', cls: 'car', body: 'hatchback', colour: 'orange' },
  { plate: '842XCA20', cls: 'car', body: 'sedan', colour: 'brown' },
  { plate: '256DPE20', cls: 'car', body: 'crossover', colour: 'white' },
  { plate: '419ATK20', cls: 'car', body: 'minivan', colour: 'silver' },
  { plate: '137OPA20', cls: 'car', body: 'sedan', colour: 'black' },
]

export const bus: SeedCar = { plate: '045AKB20', cls: 'bus', body: 'unknown', colour: 'yellow' }

export function seedPlates(): PlateEntry[] {
  let id = 0
  const e = (plate: string, owner: string, category: PlateEntry['category'], valid_to: string | null = null, note = ''): PlateEntry => ({
    id: ++id, plate, owner, category, valid_from: '2026-01-01', valid_to, note,
  })
  return [
    e('333TAX20', 'ЖШС «Ұлытау Такси»', 'taxi', '2026-12-31'),
    e('341TAX20', 'ЖШС «Ұлытау Такси»', 'taxi', '2026-12-31'),
    e('517TAX20', 'ЖК Сейітов', 'taxi', '2027-03-31'),
    e('045AKB20', 'Сәтпаев автобус паркі', 'route', null, '2-бағыт'),
    e('046AKB20', 'Сәтпаев автобус паркі', 'route', null, '5-бағыт'),
    e('112AKB20', 'Жезқазған қалалық автобус', 'route', null, '12-бағыт'),
    e('001AKM20', 'Ұлытау облысы әкімдігі', 'municipal'),
    e('014AKM20', 'Сәтпаев қаласы әкімдігі', 'municipal'),
    e('103EMS20', 'Жедел жәрдем станциясы', 'emergency'),
    e('101FIR20', 'ТЖД өрт бөлімі', 'emergency'),
    e('318ABT20', 'Ахметова Г.', 'subscriber', '2026-12-31', 'айлық абонемент'),
    e('901AOK20', 'Нұрланов Е.', 'subscriber', '2027-01-31'),
    e('552TTA20', 'Ермекова А.', 'resident', '2027-06-30', 'Сәтпаев даңғ. 96 тұрғыны'),
    e('688EHH20', 'Исабеков Д.', 'resident', '2027-06-30'),
    e('419ATK20', 'Омарова С.', 'disabled', null, 'I топ'),
    e('256DPE20', 'Сәтпаев әкімдігі қызметкері', 'staff'),
    e('137OPA20', 'Сәтпаев әкімдігі қызметкері', 'staff'),
    e('842XCA20', '—', 'blacklist', null, '3 төленбеген сессия'),
    e('666KZX02', '—', 'blacklist', null, 'ұрланған көлік ретінде іздеуде'),
  ]
}

export function seedUsers(): User[] {
  return [
    { id: 1, username: 'admin', role: 'admin', language: 'kk' },
    { id: 2, username: 'dispatcher_satpayev', role: 'operator', language: 'kk' },
    { id: 3, username: 'kassir_akimat', role: 'operator', language: 'ru' },
    { id: 4, username: 'audit', role: 'viewer', language: 'en' },
  ]
}

export function seedTariff(): Tariff {
  return {
    grace_min: 15, charge_from: 'arrival', unit: 'started_hour', day_rate: 200, night_rate: 100,
    night_from: '22:00', night_to: '07:00', daily_cap: 2000,
    category_rules: { subscriber: 0, resident: 0.5, disabled: 0, staff: 0 }, tz: 'Asia/Almaty',
  }
}

export function seedSettings(): Settings {
  return {
    language_default: 'kk', modules_enabled: ['yellow_line', 'parking'], mrp_kzt: 4325, retention_days: 14,
    yl: { grace_1_4: 60, limit_1_10: 300, grace_1_17: 30, congestion_pct: 60 },
    engine: { workers: 2, cpu_budget_pct: 80 },
  }
}

export function seedChannels(): AlertChannel[] {
  return [
    { id: 1, type: 'telegram', name: 'Кезекші топ', config: { bot_token: '***', chat_id: '-1002241837' } },
    { id: 2, type: 'webhook', name: 'Әкімдік жүйесі', config: { url: 'https://crm.example.kz/hooks/cctv' } },
    { id: 3, type: 'mqtt', name: 'Тұрақ таблосы', config: { host: '10.20.0.5', port: 1883, topic: 'parking/akimat/free' } },
  ]
}

export function seedRules(): AlertRule[] {
  return [
    { id: 1, event_type: 'violation_candidate', camera_ids: null, module: 'yellow_line', channel_ids: [1], params: {} },
    { id: 2, event_type: 'lot_almost_full', camera_ids: [4], module: 'parking', channel_ids: [1, 3], params: { threshold_pct: 90 } },
    { id: 3, event_type: 'plate_blacklisted', camera_ids: null, module: 'parking', channel_ids: [1], params: {} },
    { id: 4, event_type: 'camera_offline', camera_ids: null, module: null, channel_ids: [1, 2], params: {} },
  ]
}
