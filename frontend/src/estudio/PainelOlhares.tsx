import { useContext, useEffect, useRef, useState } from 'react'
import { MotorCtx } from './motor'

// Edit > Direct each face: o painel de cada pessoa da foto (olhar, cabeca e emocao).
// Ao trocar a foto, o servidor acha as pessoas (/api/olhares/detectar, Florence-2) e devolve
// uma miniatura de cada; os ajustes vao no Apply como JSON (backend/olhares.py).

export type AjustesOlhar = { key: string; rows: Record<string, Record<string, number>>; global: Record<string, number> }
export const OLHAR_VAZIO: AjustesOlhar = { key: '', rows: {}, global: {} }
type Regiao = { id: number; rotulo: string; miniatura: string }

const MOVIMENTO = [
  { id: 'pupil_x', rotulo: 'Eyes left / right', min: -15, max: 15 },
  { id: 'pupil_y', rotulo: 'Eyes up / down', min: -15, max: 15 },
  { id: 'rotate_yaw', rotulo: 'Head left / right', min: -20, max: 20 },
  { id: 'rotate_pitch', rotulo: 'Head up / down', min: -20, max: 20 },
  { id: 'rotate_roll', rotulo: 'Head tilt', min: -20, max: 20 },
]
const EMOCOES = ['happy', 'sad', 'angry', 'worried', 'surprised', 'afraid', 'disgusted', 'confused', 'skeptical',
  'determined', 'serious', 'relieved', 'amused', 'tired', 'shocked', 'disappointed', 'smug', 'tender']

/** Se ha algum ajuste (sem nenhum, o Apply devolveria a mesma foto). */
export const olharAjustado = (a: AjustesOlhar) =>
  !!a.key && [a.global, ...Object.values(a.rows)].some((r) => Object.values(r).some(Boolean))

function Controles({ valores, aoMudar }: { valores: Record<string, number>; aoMudar: (v: Record<string, number>) => void }) {
  const barra = (id: string, rotulo: string, min: number, max: number, passo: number) => (
    <label key={id} className="hf-rosto-item">{rotulo}
      <input type="range" min={min} max={max} step={passo} value={valores[id] ?? 0} aria-label={rotulo}
        onChange={(e) => aoMudar({ ...valores, [id]: Number(e.target.value) })}
        onDoubleClick={() => aoMudar({ ...valores, [id]: 0 })} />
      <small>{valores[id] ?? 0}</small>
    </label>
  )
  const emocoesLigadas = EMOCOES.filter((e) => valores[e]).length
  return (<>
    {MOVIMENTO.map((m) => barra(m.id, m.rotulo, m.min, m.max, 0.5))}
    <details>
      <summary>Emotions{emocoesLigadas ? ` · ${emocoesLigadas} on` : ''}</summary>
      {EMOCOES.map((e) => barra(e, e[0].toUpperCase() + e.slice(1), 0, 100, 1))}
    </details>
  </>)
}

export default function PainelOlhares({ foto, valor, aoMudar }: {
  foto: string | null; valor: AjustesOlhar; aoMudar: (v: AjustesOlhar) => void
}) {
  const [regioes, setRegioes] = useState<Regiao[]>([])
  const [estado, setEstado] = useState<'parado' | 'procurando' | 'erro'>('parado')
  const [aviso, setAviso] = useState('')
  const [semNos, setSemNos] = useState('')
  const vez = useRef(0)
  // Roda so na placa (o no FlorenceEyeline e desta maquina, nao da Comfy Cloud).
  const { naNuvem } = useContext(MotorCtx)

  useEffect(() => {
    fetch('/api/olhares').then((r) => r.json()).then((c) => setSemNos(c.disponivel ? '' : c.motivo)).catch(() => {})
  }, [])

  // Foto nova: acha as pessoas de novo (os ajustes antigos valem para outra foto e sao zerados).
  useEffect(() => {
    setRegioes([]); aoMudar(OLHAR_VAZIO)
    if (!foto || naNuvem) { setEstado('parado'); return }
    const minha = ++vez.current
    setEstado('procurando'); setAviso('')
    ;(async () => {
      try {
        const r = await fetch('/api/olhares/detectar', { method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ referencia: foto }) })
        const t = await r.json()
        if (!r.ok) throw new Error(typeof t.detail === 'string' ? t.detail : 'Could not look for people.')
        for (let i = 0; i < 300 && minha === vez.current; i++) {
          await new Promise((ok) => setTimeout(ok, 1500))
          const s = await (await fetch(`/api/olhares/${t.id}`)).json()
          if (s.estado === 'erro') throw new Error('Could not look for people in this photo.')
          if (s.estado === 'pronto') {
            const d = JSON.parse(s.resultado_texto || '{}') as { key: string; regioes: Regiao[] }
            if (minha !== vez.current) return
            setRegioes(d.regioes ?? []); aoMudar({ key: d.key, rows: {}, global: {} })
            setEstado('parado')
            if (!d.regioes?.length) setAviso('No people found in this photo.')
            return
          }
        }
      } catch (e) { if (minha === vez.current) { setEstado('erro'); setAviso(e instanceof Error ? e.message : String(e)) } }
    })()
  }, [foto, naNuvem])  // eslint-disable-line react-hooks/exhaustive-deps

  if (semNos) return <p className="hf-dica">{semNos}</p>
  if (naNuvem) return <p className="hf-dica">Direct each face runs on your GPU: switch the engine to Local.</p>
  if (!foto) return <p className="hf-dica">Add a photo: every person in it gets their own eyes, head and emotion controls.</p>
  if (estado === 'procurando') return <p className="hf-dica">Looking for the people in the photo… (the first time also downloads Florence-2, about 1.5 GB)</p>
  if (aviso) return <p className={estado === 'erro' ? 'hf-erro' : 'hf-dica'} role={estado === 'erro' ? 'alert' : undefined}>{aviso}</p>
  return (
    <div className="hf-rosto">
      {regioes.length > 1 && (
        <details className="hf-campo">
          <summary>All people <small>(added to each person)</small></summary>
          <Controles valores={valor.global} aoMudar={(g) => aoMudar({ ...valor, global: g })} />
        </details>
      )}
      {regioes.map((r) => (
        <div key={r.id} className="hf-campo">
          <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <img src={`data:image/png;base64,${r.miniatura}`} alt="" style={{ height: 48, borderRadius: 6 }} />
            {r.id + 1} · {r.rotulo}
          </span>
          <Controles valores={valor.rows[r.id] ?? {}} aoMudar={(v) => aoMudar({ ...valor, rows: { ...valor.rows, [r.id]: v } })} />
        </div>
      ))}
      {olharAjustado(valor) && <button type="button" className="hf-ajustes-limpar" onClick={() => aoMudar({ ...valor, rows: {}, global: {} })}>Reset all</button>}
    </div>
  )
}
