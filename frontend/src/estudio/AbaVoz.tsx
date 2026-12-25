import { useEffect, useRef, useState } from 'react'
import { api, urlImagem } from '../api'
import { GruposAbertos, useEscolha, BotaoNuvem } from './motor'
import { Contador, MAX_PROMPT, EVENTO_VOZES, BotaoGerar, CartaoTarefa, mensagem, teclasRadio, useCusto, useTarefas, Galeria, useLembrado, textoDoDetalhe, TituloPagina } from './comum'

// Voice: text to speech with open weights. Locally it is OmniVoice (voz.grafo);
// on Comfy Cloud, where OmniVoice is missing, Qwen3-TTS (voz.grafo_nuvem),
// which also brings a set of ready speakers.

const MODOS = [
  { id: 'narrar', rotulo: 'Narrate', icone: '🗣', frase: 'Read your text with a ready voice.' },
  { id: 'criar', rotulo: 'Design a voice', icone: '✨', frase: 'Describe a voice and hear it say your text.' },
  { id: 'clonar', rotulo: 'Clone a voice', icone: '🎙', frase: 'Copy a voice from a short recording.' },
  { id: 'limpar', rotulo: 'Clean a recording', icone: '🧹', frase: 'Remove the noise and keep only the voice (Comfy Cloud).' },
]
// Exemplos de voz para o modo "Design a voice": um clique preenche a descricao.
const VOZES_PRONTAS = [
  { rotulo: 'Warm narrator', texto: 'Warm middle-aged male narrator, deep and calm, documentary style' },
  { rotulo: 'Movie trailer', texto: 'Powerful deep male voice, dramatic movie trailer delivery, slow and intense' },
  { rotulo: 'Bright host', texto: 'Young energetic female host, bright and friendly, fast pace' },
  { rotulo: 'Soft whisper', texto: 'Soft gentle female voice, close whisper, calm and intimate' },
  { rotulo: 'Old storyteller', texto: 'Elderly man with a raspy voice, slow storyteller, slight British accent' },
]
// Vozes prontas do Narrate local: o OmniVoice nao tem lista de falantes, entao cada
// uma e um Voice Design com as tags que ele entende (genero, idade, tom, whisper)
// e seed fixa, para soar igual de um texto para outro. Medidas em 27/10/2026:
// homens 100-180 Hz, mulheres 240-350 Hz, em ingles e em portugues.
const VOZES_LOCAIS = [
  { id: '', rotulo: 'Auto', tags: '', seed: 0 },
  { id: 'warm', rotulo: 'Warm narrator', tags: 'male, middle-aged, low pitch', seed: 1101 },
  { id: 'bright', rotulo: 'Bright host', tags: 'female, young adult, high pitch', seed: 1102 },
  { id: 'trailer', rotulo: 'Movie trailer', tags: 'male, middle-aged, very low pitch', seed: 1103 },
  { id: 'storyteller', rotulo: 'Storyteller', tags: 'male, elderly, low pitch', seed: 1104 },
  { id: 'grandma', rotulo: 'Grandma', tags: 'female, elderly, moderate pitch', seed: 1105 },
  { id: 'whisper', rotulo: 'Soft whisper', tags: 'female, young adult, moderate pitch, whisper', seed: 1106 },
  { id: 'casual', rotulo: 'Young casual', tags: 'male, young adult, moderate pitch', seed: 1107 },
  { id: 'calm', rotulo: 'Calm presenter', tags: 'female, middle-aged, moderate pitch', seed: 1108 },
]
type MinhaVoz = { id: string; nome: string; tipo: 'criar' | 'clonar'; amostra: { nome: string; subpasta: string }
  instrucao?: string; seed?: number; referencia?: string; transcricao?: string }

// Fala comum: ~15 caracteres por segundo. Serve para avisar do limite do Lip Sync.
const segundosDe = (texto: string) => Math.round(texto.trim().length / 15)
// O mesmo teto do servidor (12.000 caracteres, uns 13 min de fala): antes a caixa
// aceitava qualquer tamanho e so o Generate falhava.
const MAX_TEXTO = 12000
const IDIOMAS = ['English', 'Portuguese', 'Spanish', 'French', 'German', 'Italian', 'Japanese', 'Chinese', 'Korean']
// Seed Audio 1.5 (Comfy Cloud): as vozes prontas pelo nome curto.
const VOZES_SEED = ['Vivi', 'Mindy', 'Stokie', 'Dacey', 'Tim', 'Kian', 'Cedric', 'Sophie', 'Jean', 'Magnus', 'Mabel', 'Nadia', 'Opal', 'Pearl', 'Quentin',
  'Vienna', 'Alina', 'Corinne', 'Esther', 'Freya', 'Gigi', 'Holly', 'Lyla', 'Daisy', 'Tracy', 'Jess', 'Pinky', 'Sandy', 'Sven', 'Minimi', 'Usseau',
  'Felipe', 'Han', 'Martins', 'Enzo', 'Shane', 'Felix', 'Celeste']
const VOZES_ELEVEN = ['Roger', 'Sarah', 'Laura', 'Charlie', 'George', 'Callum', 'River', 'Harry', 'Liam', 'Alice', 'Matilda', 'Will',
  'Jessica', 'Eric', 'Bella', 'Chris', 'Brian', 'Daniel', 'Lily', 'Adam', 'Bill']
const FALANTES = ['Ryan', 'Aiden', 'Dylan', 'Eric', 'Serena', 'Vivian', 'Ono_anna', 'Sohee', 'Uncle_fu']

export default function AbaVoz({ naNuvem }: { naNuvem: boolean }) {
  const tarefas = useTarefas()
  const [modo, setModo] = useState('narrar')
  const [texto, setTexto] = useLembrado('voice.texto', '')
  const [idioma, setIdioma] = useState('English')
  const [falante, setFalante] = useState('Ryan')
  const [vozLocal, setVozLocal] = useState('')
  // Amostra de cada voz pronta: a mesma frase, gerada uma vez (public/vozes/<id>.mp3).
  const [tocando, setTocando] = useState<string | null>(null)
  const player = useRef<HTMLAudioElement | null>(null)
  const ouvir = (id: string, url = `/vozes/${id}.mp3`) => {
    player.current?.pause()
    if (tocando === id) { setTocando(null); return }
    const a = new Audio(url)
    a.onended = () => setTocando((t) => (t === id ? null : t))
    player.current = a
    setTocando(id)
    a.play().catch(() => setTocando(null))
  }
  useEffect(() => () => player.current?.pause(), [])
  const [busca, setBusca] = useState('')
  // Minhas vozes: salvas pelo menu de um audio do Design ou do Clone (EVENTO_VOZES avisa).
  const [vozesMinhas, setVozesMinhas] = useState<MinhaVoz[]>([])
  useEffect(() => {
    const ler = () => { fetch('/api/voz/minhas').then((r) => (r.ok ? r.json() : [])).then(setVozesMinhas).catch(() => {}) }
    ler()
    window.addEventListener(EVENTO_VOZES, ler)
    return () => window.removeEventListener(EVENTO_VOZES, ler)
  }, [])
  const apagarMinha = async (v: MinhaVoz) => {
    if (!confirm(`Delete the voice "${v.nome}"? The audio files stay in the gallery.`)) return
    await fetch(`/api/voz/minhas/${v.id}`, { method: 'DELETE' })
    if (vozLocal === `minha:${v.id}`) setVozLocal('')
    window.dispatchEvent(new Event(EVENTO_VOZES))
  }
  const [instrucao, setInstrucao] = useLembrado('voice.instrucao', '')
  // Narrate na nuvem: "como dizer" (excited, whispering...). Era o mesmo campo da
  // descricao do Design a voice, que ia escondida no pedido do Narrate.
  const [comoDizer, setComoDizer] = useLembrado('voice.como', '')
  const [ref, setRef] = useState<{ nome: string; url: string } | null>(null)
  const [transcricao, setTranscricao] = useLembrado('voice.transcricao', '')
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  // The model follows the engine: OmniVoice on your GPU, Qwen3-TTS on Comfy Cloud.
  // Picking the other one in the menu switches the engine.
  // Na nuvem ha dois modelos: Qwen3-TTS (3 modos) e ElevenLabs (so Narrate, vozes prontas, creditos).
  const [modeloNuvem, setModeloNuvem] = useState('qwen3tts')
  const eleven = naNuvem && modeloNuvem === 'elevenlabs'
  const breeze = naNuvem && modeloNuvem === 'breeze'
  const fish = naNuvem && modeloNuvem === 'fish'
  const heygen = naNuvem && modeloNuvem === 'heygen'
  const seedAudio = naNuvem && modeloNuvem === 'seedaudio'
  const [vozSeed, setVozSeed] = useState('Vivi')
  // Gemini TTS: vozes prontas por idioma, vindas do servidor (/api/voz/gemini).
  // O Seed TTS 3.0 funciona igual (so narra, vozes por idioma): a tela trata os dois juntos.
  const gemini = naNuvem && (modeloNuvem === 'gemini' || modeloNuvem === 'seedtts3')
  const [vozesGemini, setVozesGemini] = useState<Record<string, { padrao: string; vozes: string[] }>>({})
  const [vozGemini, setVozGemini] = useState('')
  useEffect(() => {
    if (!gemini) return
    let vale = true  // trocar de modelo rapido nao deixa a lista do anterior por cima
    setVozesGemini({}); setVozGemini('')
    fetch(`/api/voz/${modeloNuvem}`).then((r) => r.json()).then((l) => { if (vale) setVozesGemini(l) }).catch(() => {})
    return () => { vale = false }
  }, [gemini, modeloNuvem])
  const limpar = modo === 'limpar'
  // Cada modelo de API so tem alguns modos: ao escolher, a tela vai para um que ele tenha.
  useEffect(() => {
    if (breeze && modo === 'narrar') setModo('criar')
    else if (fish && modo === 'criar') setModo('narrar')
    else if (heygen && modo !== 'clonar' && modo !== 'limpar') setModo('clonar')
    else if (gemini && modo !== 'narrar' && modo !== 'limpar') setModo('narrar')
  }, [breeze, fish, heygen, gemini, modo])
  // Limite de texto de cada modelo (o servidor recusa acima disso).
  const maxTexto = breeze ? 1000 : eleven || heygen || seedAudio || gemini ? 5000 : MAX_TEXTO
  const [vozEleven, setVozEleven] = useState('Roger')
  const escolher = useEscolha((id) => { if (id === 'qwen3tts' || id === 'elevenlabs' || id === 'breeze' || id === 'fish' || id === 'heygen' || id === 'seedaudio' || id === 'gemini' || id === 'seedtts3') setModeloNuvem(id) })

  // Narrate local com voz pronta = Voice Design com as tags e a seed dela.
  const pronta = modo === 'narrar' && !naNuvem ? VOZES_LOCAIS.find((v) => v.id === vozLocal && v.tags) : undefined
  // Voz salva: refaz o Design (descricao + seed) ou o Clone (gravacao + transcricao).
  const minhasVisiveis = vozesMinhas.filter((v) => v.nome.toLowerCase().includes(busca.trim().toLowerCase()))
  const minha = modo === 'narrar' && !naNuvem ? vozesMinhas.find((v) => `minha:${v.id}` === vozLocal) : undefined
  const pedido = limpar ? {
    modelo: 'voz', modo_voz: 'limpar', prompt: 'x', proporcao: '1:1', referencia_voz: ref?.nome ?? '',
  } : breeze ? {
    modelo: 'voz', modelo_voz: 'breeze', modo_voz: modo, prompt: texto.trim() || 'x', proporcao: '1:1', idioma_voz: idioma,
    instrucao_voz: modo === 'criar' ? instrucao.trim() : '', referencia_voz: modo === 'clonar' ? ref?.nome ?? '' : '',
  } : heygen ? {
    modelo: 'voz', modelo_voz: 'heygen', modo_voz: 'clonar', prompt: texto.trim() || 'x', proporcao: '1:1', idioma_voz: idioma,
    referencia_voz: ref?.nome ?? '',
  } : gemini ? {
    modelo: 'voz', modelo_voz: modeloNuvem, modo_voz: 'narrar', prompt: texto.trim() || 'x', proporcao: '1:1', idioma_voz: idioma,
    voz_gemini: vozesGemini[idioma]?.vozes.includes(vozGemini) ? vozGemini : '', instrucao_voz: comoDizer.trim(),
  } : seedAudio ? {
    modelo: 'voz', modelo_voz: 'seedaudio', modo_voz: modo, prompt: texto.trim() || 'x', proporcao: '1:1', idioma_voz: idioma,
    falante_voz: vozSeed, instrucao_voz: modo === 'criar' ? instrucao.trim() : modo === 'narrar' ? comoDizer.trim() : '',
    referencia_voz: modo === 'clonar' ? ref?.nome ?? '' : '',
  } : fish ? {
    modelo: 'voz', modelo_voz: 'fish', modo_voz: modo, prompt: texto.trim() || 'x', proporcao: '1:1', idioma_voz: idioma,
    referencia_voz: modo === 'clonar' ? ref?.nome ?? '' : '',
  } : eleven ? {
    modelo: 'voz', modelo_voz: 'elevenlabs', modo_voz: 'narrar', prompt: texto.trim() || 'x', proporcao: '1:1', idioma_voz: idioma,
    falante_voz: vozEleven, instrucao_voz: comoDizer.trim().replace(/[\[\]]/g, ''),
  } : minha ? {
    modelo: 'voz', modo_voz: minha.tipo, prompt: texto.trim() || 'x', proporcao: '1:1', idioma_voz: idioma, falante_voz: falante,
    ...(minha.tipo === 'criar' ? { instrucao_voz: minha.instrucao, seed: minha.seed }
      : { instrucao_voz: '', referencia_voz: minha.referencia, transcricao_voz: minha.transcricao ?? '' }),
  } : {
    modelo: 'voz', modo_voz: pronta ? 'criar' : modo, prompt: texto.trim() || 'x', proporcao: '1:1', idioma_voz: idioma,
    falante_voz: falante,
    instrucao_voz: pronta ? pronta.tags : modo === 'criar' ? instrucao.trim() : modo === 'narrar' && naNuvem ? comoDizer.trim() : '', ...(pronta ? { seed: pronta.seed } : {}),
    referencia_voz: modo === 'clonar' ? ref?.nome ?? '' : '', transcricao_voz: modo === 'clonar' ? transcricao.trim() : '',
  }
  const custo = useCusto(pedido)
  // O que o motor tem: sem os nos do OmniVoice (TTS Audio Suite) a voz local nao
  // gera. Antes a aba nao perguntava e o Generate ficava ligado.
  const [caps, setCaps] = useState<{ disponivel: boolean; motivo: string; design?: boolean } | null>(null)
  useEffect(() => {
    setCaps(null)
    fetch('/api/voz').then((r) => r.json()).then(setCaps).catch(() => setCaps(null))
  }, [naNuvem])
  const semMotor = !eleven && !breeze && !fish && !heygen && !seedAudio && !gemini && !limpar && !!caps && (!caps.disponivel || (modo === 'criar' && caps.design === false))
  // Quais modos cada modelo de API aceita; "limpar" so existe na nuvem.
  const modoNaoSuportado = (eleven && modo !== 'narrar') || (breeze && modo === 'narrar') || (fish && modo === 'criar') || (heygen && modo !== 'clonar') || (gemini && modo !== 'narrar') || (limpar && !naNuvem)
  const pronto = limpar ? naNuvem && !!ref : !semMotor && !modoNaoSuportado && !!texto.trim() && (modo !== 'criar' || !!instrucao.trim())
    && (modo !== 'clonar' || (!!ref && (naNuvem || !!transcricao.trim())))
  // O que falta para o Generate ligar (antes ficava desligado sem dizer por que).
  const falta = semMotor ? null
    : limpar ? (!naNuvem ? 'Cleaning a recording runs on Comfy Cloud.' : !ref ? 'Add the recording to clean.' : null)
    : breeze && modo === 'narrar' ? 'Breeze needs a voice: switch to Design a voice or Clone a voice.'
    : fish && modo === 'criar' ? 'Fish Audio narrates with a random voice or clones a recording: switch to Narrate or Clone a voice.'
    : heygen && modo !== 'clonar' ? 'HeyGen Voice clones a recording: switch to Clone a voice.'
    : gemini && modo !== 'narrar' ? `${modeloNuvem === 'seedtts3' ? 'Seed TTS 3.0' : 'Gemini TTS'} narrates with its ready voices: switch to Narrate.`
    : eleven && modo !== 'narrar' ? 'ElevenLabs only narrates with its ready voices: switch to Narrate, or pick Qwen3-TTS.'
    : modo === 'criar' && !instrucao.trim() ? 'Describe the voice (or pick an example) to design it.'
    : modo === 'clonar' && !ref ? 'Add a voice sample to clone.'
    : modo === 'clonar' && !naNuvem && !transcricao.trim() ? 'Type what the sample says, word for word (needed on your GPU).'
    : !texto.trim() ? 'Write what to say.' : null

  const enviar = async (f: File) => {
    setEnviando(true); setErro(null)
    try { setRef({ nome: (await api.enviarAudio(f)).nome, url: URL.createObjectURL(f) }) }
    catch (e) { setErro(mensagem(e)) } finally { setEnviando(false) }
  }

  const gerar = async () => {
    setErro(null)
    try {
      const r = await fetch('/api/gerar', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...pedido, prompt: texto.trim() }) })
      if (!r.ok) throw new Error(textoDoDetalhe((await r.json().catch(() => ({}))).detail, 'Could not start the voice.'))
    } catch (e) { setErro(mensagem(e)) }
  }

  const minhas = tarefas.filter((t) => t.modelo === 'voz')

  return (
    <div className="hf-aba hf-img hf-vzn">
      <TituloPagina antes="Give it a" destaque="voice" sub="Narration, a voice made from a description, or a clone of a recording. Use it in Lip Sync next." />

      <div className="hf-vz-modos" role="radiogroup" aria-label="Mode" onKeyDown={teclasRadio}>
        {MODOS.map((m) => (
          <button key={m.id} type="button" role="radio" aria-checked={modo === m.id} tabIndex={modo === m.id ? 0 : -1} className="hf-vz-modo"
            data-ativo={modo === m.id} onClick={() => setModo(m.id)}>
            <span aria-hidden>{m.icone}</span><b>{m.rotulo}</b><small>{m.frase}</small>
          </button>
        ))}
      </div>

      <div className="hf-barra-prompt">
        <div className="hf-vz-corpo">
          <section className="hf-vz-coluna">
            <div className="hf-vzn-cabeca">
              <span className="hf-grupo-rotulo">The voice</span>
              {modo === 'narrar' && !fish && <label className="hf-vfx-busca hf-vzn-busca"><span aria-hidden>⌕</span>
                <input value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Search voices…" aria-label="Search voices" /></label>}
            </div>
            {modo === 'narrar' && fish && <p className="hf-dica">Fish Audio picks a random voice each time. To keep one voice, use <b>Clone a voice</b> with a short recording. Emotion tags like [whispering] or [excited] go inside your text.</p>}
            {modo === 'narrar' && !fish && (naNuvem ? (
              <>
                <div className="hf-vzn-lista" role="radiogroup" aria-label="Speaker">
                  {(eleven ? VOZES_ELEVEN : seedAudio ? VOZES_SEED : gemini ? (vozesGemini[idioma]?.vozes ?? []) : FALANTES).filter((f) => f.toLowerCase().includes(busca.trim().toLowerCase())).map((f) => (
                    <button key={f} type="button" role="radio" aria-checked={(eleven ? vozEleven : seedAudio ? vozSeed : gemini ? (vozGemini || vozesGemini[idioma]?.padrao) : falante) === f} data-ativo={(eleven ? vozEleven : seedAudio ? vozSeed : gemini ? (vozGemini || vozesGemini[idioma]?.padrao) : falante) === f}
                      onClick={() => (eleven ? setVozEleven(f) : seedAudio ? setVozSeed(f) : gemini ? setVozGemini(f) : setFalante(f))}>
                      <i aria-hidden>{f[0]}</i><b>{f.replace('_', ' ')}</b>
                    </button>
                  ))}
                </div>
                <input className="hf-campo" value={comoDizer} onChange={(e) => setComoDizer(e.target.value)} aria-label="How to say it"
                  placeholder={eleven ? 'Optional: an emotion tag, e.g. whispers, excited, sad' : 'Optional: how to say it, e.g. excited, whispering, sad'} />
              </>
            ) : (
              <>
                <div className="hf-vzn-lista" role="radiogroup" aria-label="Voice">
                  <details className="hf-vzn-grupo" open>
                  <summary>Default voices</summary>
                  {VOZES_LOCAIS.filter((v) => `${v.rotulo} ${v.tags}`.toLowerCase().includes(busca.trim().toLowerCase())).map((v) => (
                    <button key={v.id} type="button" role="radio" aria-checked={vozLocal === v.id} data-ativo={vozLocal === v.id} onClick={() => setVozLocal(v.id)}>
                      <i aria-hidden>{v.rotulo[0]}</i><b>{v.rotulo}</b>
                      {v.tags && <span>{v.tags.split(', ').map((t) => <small key={t}>{t}</small>)}</span>}
                      {v.id
                        ? <span role="button" tabIndex={0} className="hf-vzn-ouvir" data-tocando={tocando === v.id || undefined}
                            title={tocando === v.id ? 'Stop' : 'Hear this voice'} aria-label={`${tocando === v.id ? 'Stop' : 'Hear'} ${v.rotulo}`}
                            onClick={(e) => { e.stopPropagation(); ouvir(v.id) }}
                            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); ouvir(v.id) } }}>
                            {tocando === v.id
                              ? <svg viewBox="0 0 12 12" width="10" height="10" aria-hidden><rect x="2" y="2" width="8" height="8" rx="1.5" fill="currentColor" /></svg>
                              : <svg viewBox="0 0 12 12" width="11" height="11" aria-hidden><path d="M3.5 1.8v8.4a.6.6 0 0 0 .9.5l6.6-4.2a.6.6 0 0 0 0-1L4.4 1.3a.6.6 0 0 0-.9.5z" fill="currentColor" /></svg>}</span>
                        : <em className="hf-vzn-varia">varies each time</em>}
                    </button>
                  ))}
                  </details>
                  <details className="hf-vzn-grupo" open={vozesMinhas.length > 0 || undefined}>
                  <summary>My voices <small>{vozesMinhas.length}</small></summary>
                  {vozesMinhas.length === 0 && <p className="hf-vzn-vazio">No saved voices yet. Make one in <b>Design a voice</b> or <b>Clone a voice</b>, then use <b>⋮ → Save to my voices</b> on the result.</p>}
                    {minhasVisiveis.map((v) => {
                      const id = `minha:${v.id}`
                      return (
                        <button key={id} type="button" role="radio" aria-checked={vozLocal === id} data-ativo={vozLocal === id} onClick={() => setVozLocal(id)}>
                          <i aria-hidden>{v.nome[0]?.toUpperCase()}</i><b>{v.nome}</b>
                          <span><small>{v.tipo === 'criar' ? 'designed' : 'cloned'}</small>
                            <small className="hf-vzn-apagar" role="button" tabIndex={0} title="Delete this voice"
                              onClick={(e) => { e.stopPropagation(); void apagarMinha(v) }}
                              onKeyDown={(e) => { if (e.key === 'Enter') { e.stopPropagation(); void apagarMinha(v) } }}>delete</small></span>
                          <span role="button" tabIndex={0} className="hf-vzn-ouvir" data-tocando={tocando === id || undefined}
                            title={tocando === id ? 'Stop' : 'Hear this voice'} aria-label={`${tocando === id ? 'Stop' : 'Hear'} ${v.nome}`}
                            onClick={(e) => { e.stopPropagation(); ouvir(id, urlImagem(v.amostra)) }}
                            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); ouvir(id, urlImagem(v.amostra)) } }}>
                            {tocando === id ? <svg viewBox="0 0 12 12" width="10" height="10" aria-hidden><rect x="2" y="2" width="8" height="8" rx="1.5" fill="currentColor" /></svg> : <svg viewBox="0 0 12 12" width="11" height="11" aria-hidden><path d="M3.5 1.8v8.4a.6.6 0 0 0 .9.5l6.6-4.2a.6.6 0 0 0 0-1L4.4 1.3a.6.6 0 0 0-.9.5z" fill="currentColor" /></svg>}</span>
                        </button>
                      )
                    })}
                  </details>
                </div>
                <p className="hf-dica">{vozLocal ? 'The same voice in any language.' : 'Auto: OmniVoice picks a natural voice for the language.'} Want your own? Use <b>Design a voice</b> or <b>Clone a voice</b>, then <b>⋮ → Save to my voices</b> on the result.</p>
              </>
            ))}
            {modo === 'criar' && (
              <>
                <textarea aria-label="Voice description" className="hf-vz-caixa" value={instrucao} onChange={(e) => setInstrucao(e.target.value)} rows={4}
                  placeholder="Describe the voice: age, tone, pace, accent… e.g. warm elderly man, deep and slow, slight British accent" /><Contador texto={instrucao} limite={MAX_PROMPT} />
                <div className="hf-vz-exemplos">
                  {VOZES_PRONTAS.map((v) => (
                    <button key={v.rotulo} type="button" className="hf-botao-sec" onClick={() => setInstrucao(v.texto)}>{v.rotulo}</button>
                  ))}
                </div>
              </>
            )}
            {(modo === 'clonar' || limpar) && (
              <>
                <label className="hf-slot hf-vz-amostra" data-cheio={!!ref}>
                  {ref
                    ? <span className="hf-fala"><audio src={ref.url} controls onClick={(e) => e.preventDefault()} /></span>
                    : <span>{enviando ? 'Uploading…' : limpar ? '+ Recording to clean' : '+ Voice sample'}<small>{limpar ? 'speech with background noise' : '5–20 s, one speaker, no music'}</small></span>}
                  <input type="file" accept=".wav,.mp3,.flac,.m4a,.ogg,audio/*" className="hf-arquivo"
                    onChange={(e) => { const f = e.target.files?.[0]; if (f) enviar(f) }} />
                </label>
                {ref && <button type="button" className="hf-botao-sec" onClick={() => setRef(null)}>Remove sample</button>}
                {!limpar && <textarea aria-label="What the sample says" className="hf-vz-caixa" value={transcricao} onChange={(e) => setTranscricao(e.target.value)} rows={3}
                  placeholder={naNuvem ? 'Optional: what is said in the sample, word for word (better clone)' : 'What is said in the sample, word for word'} />}
              </>
            )}
          </section>

          <section className="hf-vz-coluna hf-vz-texto">
            <span className="hf-grupo-rotulo">{limpar ? 'How it works' : 'What to say'}</span>
            {limpar ? <p className="hf-dica">Add a recording in the Voice panel. ElevenLabs removes the background noise and keeps only the voice. There is no text to write.</p> : <>
            <textarea value={texto} onChange={(e) => setTexto(e.target.value)} rows={7} maxLength={maxTexto}
              placeholder="The text to speak…" aria-label="The text to speak" /><Contador texto={texto} limite={maxTexto} />
            <span className="hf-dica">
              {texto.length.toLocaleString('en-US')} / {maxTexto.toLocaleString('en-US')} characters · about {segundosDe(texto)} s of speech
              {/* Narracao longa e valida; so o Lip Sync aceita ate 30 s de fala. */}
              {segundosDe(texto) > 30 && <b className="hf-vz-longo"> · fine for narration, but over the 30 s that Lip Sync takes</b>}
              {texto.length >= maxTexto && <b className="hf-vz-longo"> · limit reached</b>}
            </span>
            </>}
          </section>

          <aside className="hf-vz-coluna hf-vzn-dir" aria-label="Settings">
            <span className="hf-grupo-rotulo">Settings</span>
          {!limpar && <><label className="hf-campo"><span>Model</span><select className="hf-select" value={naNuvem ? `nuvem:${modeloNuvem}` : 'local:omnivoice'} onChange={(e) => escolher(e.target.value)} aria-label="Model">
            <GruposAbertos itens={[{ id: 'omnivoice', rotulo: 'OmniVoice', soLocal: true, naoInstalado: !naNuvem && !!caps && !caps.disponivel, falta: 'not installed' },
              { id: 'qwen3tts', rotulo: 'Qwen3-TTS', soNuvem: true },
              { id: 'elevenlabs', rotulo: 'ElevenLabs v3 (API)', soNuvem: true },
              { id: 'breeze', rotulo: 'Breeze TTS 2 (API)', soNuvem: true },
              { id: 'fish', rotulo: 'Fish Audio S3 Pro (API)', soNuvem: true },
              { id: 'heygen', rotulo: 'HeyGen Voice 1.0 (API)', soNuvem: true },
              { id: 'seedaudio', rotulo: 'ByteDance Seed Audio 1.5 (API)', soNuvem: true },
              { id: 'gemini', rotulo: 'Google Gemini TTS 3.8 (API)', soNuvem: true },
              { id: 'seedtts3', rotulo: 'ByteDance Seed TTS 3.0 (API)', soNuvem: true }]} />
          </select></label>
          <label className="hf-campo"><span>Language</span><select className="hf-select" value={idioma} onChange={(e) => setIdioma(e.target.value)} aria-label="Language">
            {IDIOMAS.map((i) => <option key={i}>{i}</option>)}
          </select></label></>}
            <BotaoGerar rotulo="Generate ✦" est={custo} desligado={!pronto} aoClicar={gerar} />
          </aside>
        </div>
        {falta && <p className="hf-dica" role="status">{falta}{limpar && !naNuvem && <> <BotaoNuvem /></>}</p>}
        {semMotor && <p className="hf-erro" role="alert">{naNuvem ? 'Voice design is not available here.' : 'OmniVoice is not installed in your ComfyUI'}{caps?.motivo ? ` (${caps.motivo})` : ''}. Install the TTS Audio Suite nodes, or pick Qwen3-TTS (Comfy Cloud) in the menu.</p>}
        {erro && <p className="hf-erro" role="alert">{erro}</p>}
      </div>

      <section className="hf-img-recentes hf-lsn-recentes" aria-label="Recent voices">
      <span className="hf-img-titulo">Recent voices</span>
      <Galeria tipo="audio">
        {minhas.map((t) => <CartaoTarefa key={t.id} t={t} />)}
        {minhas.length === 0 && <p className="hf-vazio">Your voices will appear here.</p>}
      </Galeria>
      </section>
    </div>
  )
}
