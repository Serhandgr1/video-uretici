// "Claude Code'u Projelere Entegre Etme Kılavuzu" (Serhan, 14 Nov 2026) as an animated presentation video.
// One composition 'sunum': scenes one after another, every scene stays as long as its text needs to be read.
// Render: node toplu.mjs with {"id": "sunum", "props": {"seconds": <any>}} - the length comes from SCENES.
import React from 'react';
import {AbsoluteFill, Easing, interpolate, Sequence, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Dust, GOLD, SANS, SERIF, clamp} from './ortak';

const FPS = 30;
export const CORAL = '#e0896a';
export const BLUE = '#7fb2ff';
export const TEAL = '#7fd1c7';
export const MONO = '"Cascadia Code", Consolas, monospace';
export const INK = '#e9e6df';
export const DIM = '#a8a39a';

// ---------- building blocks ----------
export const Back: React.FC = () => {
  const f = useCurrentFrame();
  const x = 50 + Math.sin(f / 240) * 8, y = 40 + Math.cos(f / 300) * 6;
  return (
    <AbsoluteFill style={{background: `radial-gradient(circle at ${x}% ${y}%, #1b2133 0%, #0b0d14 55%, #06070b 100%)`}}>
      <AbsoluteFill style={{opacity: 0.07, backgroundImage:
        'linear-gradient(rgba(255,255,255,0.6) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.6) 1px, transparent 1px)',
        backgroundSize: '80px 80px', transform: `translateY(${(f * 0.15) % 80}px)`}} />
      <Dust n={35} color="rgba(232,196,124,0.35)" />
    </AbsoluteFill>
  );
};

export const In: React.FC<{d?: number; children: React.ReactNode; style?: React.CSSProperties; x?: number}> = ({d = 0, children, style, x = 0}) => {
  const f = useCurrentFrame();
  const o = interpolate(f, [d, d + 14], [0, 1], clamp);
  const t = interpolate(f, [d, d + 18], [24, 0], {...clamp, easing: Easing.out(Easing.cubic)});
  return <div style={{opacity: o, transform: `translate(${x ? (1 - o) * x : 0}px, ${x ? 0 : t}px)`, ...style}}>{children}</div>;
};

export const Scene: React.FC<{len: number; children: React.ReactNode}> = ({len, children}) => {
  const f = useCurrentFrame();
  const o = interpolate(f, [0, 12, len - 12, len], [0, 1, 1, 0], clamp);
  return <AbsoluteFill style={{opacity: o}}>{children}</AbsoluteFill>;
};

export const Head: React.FC<{kicker?: string; title: string}> = ({kicker, title}) => (
  <div style={{position: 'absolute', left: 120, top: 80, right: 120}}>
    {kicker ? <In d={4}><div style={{color: CORAL, fontFamily: SANS, fontSize: 26, letterSpacing: 6, fontWeight: 600}}>{kicker}</div></In> : null}
    <In d={10}><div style={{color: 'white', fontFamily: SERIF, fontSize: 64, fontWeight: 700, marginTop: 10, lineHeight: 1.1}}>{title}</div></In>
    <In d={16}><div style={{width: 120, height: 4, background: GOLD, borderRadius: 2, marginTop: 22}} /></In>
  </div>
);

export const Foot: React.FC<{text: string; d?: number}> = ({text, d = 60}) => (
  <In d={d} style={{position: 'absolute', left: 120, right: 120, bottom: 70}}>
    <div style={{color: GOLD, fontFamily: SANS, fontSize: 28, lineHeight: 1.45, borderLeft: `4px solid ${GOLD}`, paddingLeft: 22}}>{text}</div>
  </In>
);

export const Bullets: React.FC<{items: string[]; d?: number; num?: boolean; size?: number; top?: number; gap?: number; step?: number}> =
  ({items, d = 24, num = false, size = 36, top = 280, gap = 26, step = 22}) => (
  <div style={{position: 'absolute', left: 120, right: 140, top}}>
    {items.map((t, i) => {
      const [b, ...rest] = t.split('::');
      return (
        <In key={i} d={d + i * step} x={-30} style={{display: 'flex', gap: 22, marginBottom: gap, alignItems: 'flex-start'}}>
          <div style={{minWidth: num ? 52 : 18, height: num ? 52 : 18, marginTop: num ? 0 : 14, borderRadius: num ? 26 : 9,
            background: num ? 'rgba(224,137,106,0.18)' : CORAL, border: num ? `2px solid ${CORAL}` : 'none', color: CORAL,
            fontFamily: SANS, fontWeight: 700, fontSize: 26, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>{num ? i + 1 : ''}</div>
          <div style={{color: INK, fontFamily: SANS, fontSize: size, lineHeight: 1.38}}>
            {rest.length ? <><b style={{color: 'white'}}>{b}</b><span style={{color: DIM}}> — {rest.join('::')}</span></> : t}
          </div>
        </In>
      );
    })}
  </div>
);

export const Card: React.FC<{title: string; body: string; color?: string; code?: string; d: number; w?: number | string; h?: number}> =
  ({title, body, color = CORAL, code, d, w = '100%', h}) => (
  <In d={d} style={{width: w, height: h, boxSizing: 'border-box', padding: '26px 28px', borderRadius: 18,
    background: 'rgba(255,255,255,0.045)', border: '1px solid rgba(255,255,255,0.09)', borderTop: `4px solid ${color}`}}>
    <div style={{color: 'white', fontFamily: SERIF, fontSize: 38, fontWeight: 700}}>{title}</div>
    <div style={{color: INK, fontFamily: SANS, fontSize: 29, lineHeight: 1.42, marginTop: 14}}>{body}</div>
    {code ? <div style={{marginTop: 14, fontFamily: MONO, fontSize: 19, color: TEAL, background: 'rgba(0,0,0,0.35)', padding: '10px 14px',
      borderRadius: 8, wordBreak: 'break-all'}}>{code}</div> : null}
  </In>
);

export const Grid: React.FC<{cols: number; top?: number; gap?: number; children: React.ReactNode}> = ({cols, top = 290, gap = 26, children}) => (
  <div style={{position: 'absolute', left: 120, right: 120, top, display: 'grid', gridTemplateColumns: `repeat(${cols}, 1fr)`, gap}}>{children}</div>
);

export const Table: React.FC<{head: string[]; rows: string[][]; d?: number; top?: number; size?: number; widths?: string; mono?: number}> =
  ({head, rows, d = 24, top = 280, size = 30, widths, mono = -1}) => (
  <div style={{position: 'absolute', left: 120, right: 120, top}}>
    <In d={d} style={{display: 'grid', gridTemplateColumns: widths || `repeat(${head.length}, 1fr)`, gap: 0,
      borderBottom: `2px solid ${GOLD}`, paddingBottom: 12}}>
      {head.map((h, i) => <div key={i} style={{color: GOLD, fontFamily: SANS, fontSize: size - 2, fontWeight: 700, letterSpacing: 1, paddingRight: 20}}>{h}</div>)}
    </In>
    {rows.map((r, k) => (
      <In key={k} d={d + 10 + k * 14} style={{display: 'grid', gridTemplateColumns: widths || `repeat(${head.length}, 1fr)`,
        padding: '18px 0', borderBottom: '1px solid rgba(255,255,255,0.08)', background: k % 2 ? 'rgba(255,255,255,0.02)' : 'transparent'}}>
        {r.map((c, i) => <div key={i} style={{color: i === 0 ? 'white' : INK, fontFamily: i === mono ? MONO : SANS,
          fontSize: i === mono ? size - 6 : size, fontWeight: i === 0 ? 600 : 400, lineHeight: 1.35, paddingRight: 20,
          ...(i === mono ? {color: TEAL, wordBreak: 'break-all'} : {})}}>{c}</div>)}
      </In>
    ))}
  </div>
);

export const Code: React.FC<{text: string; d?: number; left?: number; top?: number; width?: number; size?: number; title?: string; speed?: number}> =
  ({text, d = 20, left = 120, top = 280, width = 1000, size = 26, title, speed = 1.4}) => {
  const f = useCurrentFrame();
  const n = Math.floor(interpolate(f, [d + 10, d + 10 + text.length / speed], [0, text.length], clamp));
  return (
    <In d={d} style={{position: 'absolute', left, top, width, borderRadius: 16, overflow: 'hidden',
      background: '#0f1320', border: '1px solid rgba(255,255,255,0.1)', boxShadow: '0 20px 60px rgba(0,0,0,0.5)'}}>
      <div style={{display: 'flex', gap: 10, padding: '14px 18px', background: 'rgba(255,255,255,0.05)', alignItems: 'center'}}>
        {['#ff6b5f', '#ffbd2e', '#28c840'].map((c) => <div key={c} style={{width: 14, height: 14, borderRadius: 7, background: c}} />)}
        <div style={{color: DIM, fontFamily: MONO, fontSize: 20, marginLeft: 14}}>{title}</div>
      </div>
      <pre style={{margin: 0, padding: '22px 26px', color: '#dfe6f3', fontFamily: MONO, fontSize: size, lineHeight: 1.5, whiteSpace: 'pre-wrap'}}>
        {text.slice(0, n)}<span style={{color: CORAL, opacity: n < text.length || Math.floor(f / 15) % 2 ? 1 : 0}}>▌</span>
      </pre>
    </In>
  );
};

export const Node: React.FC<{x: number; y: number; w?: number; label: string; sub?: string; color?: string; d: number}> =
  ({x, y, w = 330, label, sub, color = CORAL, d}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame: f - d, fps, config: {damping: 14}});
  return (
    <div style={{position: 'absolute', left: x - w / 2, top: y - 70, width: w, height: 140, transform: `scale(${s})`, borderRadius: 20,
      background: 'rgba(255,255,255,0.05)', border: `2px solid ${color}`, display: 'flex', flexDirection: 'column',
      alignItems: 'center', justifyContent: 'center', boxShadow: `0 0 40px ${color}33`}}>
      <div style={{color: 'white', fontFamily: SERIF, fontSize: 32, fontWeight: 700, textAlign: 'center'}}>{label}</div>
      {sub ? <div style={{color: DIM, fontFamily: SANS, fontSize: 21, marginTop: 6, textAlign: 'center', padding: '0 14px'}}>{sub}</div> : null}
    </div>
  );
};

export const Arrow: React.FC<{x1: number; y1: number; x2: number; y2: number; d: number; color?: string; label?: string}> =
  ({x1, y1, x2, y2, d, color = GOLD, label}) => {
  const f = useCurrentFrame();
  const p = interpolate(f, [d, d + 18], [0, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});
  const xe = x1 + (x2 - x1) * p, ye = y1 + (y2 - y1) * p;
  const ang = Math.atan2(y2 - y1, x2 - x1);
  const dot = ((f - d) % 50) / 50;
  return (
    <svg width={1920} height={1080} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}}>
      <line x1={x1} y1={y1} x2={xe} y2={ye} stroke={color} strokeWidth={4} strokeDasharray="12 10" />
      {p > 0.98 ? <>
        <polygon points={`${x2},${y2} ${x2 - 22 * Math.cos(ang - 0.4)},${y2 - 22 * Math.sin(ang - 0.4)} ${x2 - 22 * Math.cos(ang + 0.4)},${y2 - 22 * Math.sin(ang + 0.4)}`} fill={color} />
        <circle cx={x1 + (x2 - x1) * dot} cy={y1 + (y2 - y1) * dot} r={7} fill="white" opacity={0.85} />
      </> : null}
      {label && p > 0.5 ? <text x={(x1 + x2) / 2} y={(y1 + y2) / 2 - 18} fill={INK} fontFamily="Segoe UI" fontSize={22} textAnchor="middle">{label}</text> : null}
    </svg>
  );
};

// ---------- the scenes ----------
type S = {sec: number; el: React.FC<{len: number}>};

const SCENES: S[] = [
  {sec: 9, el: () => {
    const f = useCurrentFrame();
    const g = interpolate(f, [0, 60], [0.6, 1], clamp);
    return (
      <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', flexDirection: 'column'}}>
        <div style={{position: 'absolute', width: 900, height: 900, borderRadius: 450, background: `radial-gradient(circle, ${CORAL}33, transparent 65%)`,
          transform: `scale(${g})`}} />
        <In d={6}><div style={{color: CORAL, fontFamily: SANS, fontSize: 30, letterSpacing: 10, fontWeight: 600}}>KILAVUZ</div></In>
        <In d={14}><div style={{color: 'white', fontFamily: SERIF, fontSize: 92, fontWeight: 700, textAlign: 'center', lineHeight: 1.08, marginTop: 20}}>
          Claude Code'u<br />Projelere Entegre Etme</div></In>
        <In d={34}><div style={{color: GOLD, fontFamily: SERIF, fontSize: 44, fontStyle: 'italic', marginTop: 36}}>Modeli değil, projeyi hazırlayın.</div></In>
        <In d={50}><div style={{color: DIM, fontFamily: SANS, fontSize: 26, marginTop: 40}}>14 Kasım 2026 · @Serhan</div></In>
      </AbsoluteFill>
    );
  }},
  {sec: 20, el: () => {
    const f = useCurrentFrame();
    const fill = interpolate(f, [40, 220], [0.08, 0.92], {...clamp, easing: Easing.inOut(Easing.quad)});
    const col = fill < 0.6 ? TEAL : fill < 0.8 ? GOLD : '#ff6b5f';
    return (<>
      <Head kicker="SORUN" title="Her oturum sıfırdan başlar" />
      <Bullets top={300} items={[
        'Claude projeyi her oturumda yeniden keşfeder.',
        'Bağlam penceresi hızla dolar; doldukça performans düşer.',
        'Kalıcı bilgiyi taşıyan şey modelin kendisi değil, projeye bıraktığınız bağlamdır.',
      ]} />
      <In d={40} style={{position: 'absolute', left: 120, right: 120, top: 720}}>
        <div style={{color: DIM, fontFamily: SANS, fontSize: 24, marginBottom: 12}}>Bağlam penceresi</div>
        <div style={{height: 34, borderRadius: 17, background: 'rgba(255,255,255,0.08)', overflow: 'hidden'}}>
          <div style={{width: `${fill * 100}%`, height: '100%', background: col, borderRadius: 17, boxShadow: `0 0 24px ${col}`}} />
        </div>
        <div style={{color: col, fontFamily: SANS, fontSize: 26, marginTop: 10, textAlign: 'right'}}>%{Math.round(fill * 100)} dolu</div>
      </In>
      <Foot d={180} text="Çözüm: Claude'a anlatmak istediklerinizi sohbete değil, projeye yazın." />
    </>);
  }},
  {sec: 22, el: () => (<>
    <Head kicker="ÖZET" title="Dört parça" />
    <Grid cols={2} top={300} gap={34}>
      <Card d={24} title="Entegrasyon" body="Projeye CLAUDE.md ve .claude/ klasörü ekleyip ekiple git üzerinden paylaşmak." />
      <Card d={44} color={BLUE} title="VS Code" body="Resmi eklenti: Claude'un değişikliklerini editörde diff olarak gösteren grafik panel." />
      <Card d={64} color={TEAL} title="Eklentiler" body="Plugin'ler skill, subagent, hook ve MCP sunucularını tek paket olarak kurar." />
      <Card d={84} color={GOLD} title="Hafıza" body="CLAUDE.md, otomatik hafıza ve claude-mem / Serena gibi araçlarla her oturumda baştan taramamak." />
    </Grid>
  </>)},
  {sec: 28, el: () => (<>
    <Head kicker="1 · ENTEGRASYON" title="Bilgi nereye yazılır?" />
    <Table top={270} size={30} widths="1.25fr 1.35fr 1fr" mono={0} head={['DOSYA / KLASÖR', 'NE İŞE YARAR', 'KİME AÇIK']} rows={[
      ['./CLAUDE.md · ./.claude/CLAUDE.md', 'Proje standartları, komutlar, mimari', 'Ekip (git)'],
      ['CLAUDE.local.md', 'Projeye özel kişisel tercihler', 'Sadece siz (.gitignore)'],
      ['~/.claude/CLAUDE.md', 'Tüm projelerde geçen kişisel tercihler', 'Sadece siz'],
      ['.claude/rules/', 'Belirli dosya veya klasörlere özel kurallar', 'Ekip (git)'],
      ['.claude/skills/ · .claude/agents/', "Tekrarlanan prosedürler, özel subagent'lar", 'Ekip (git)'],
      ['settings.json', "İzin kuralları, hook'lar, MCP", 'Kullanıcı · proje · yerel'],
    ]} />
    <Foot d={140} text="CLAUDE.md dosyaları klasörden yukarı doğru birleşir; biri diğerini ezmez. Kök genel kuralları, alt klasör servise özel kuralları taşır." />
  </>)},
  {sec: 32, el: () => (<>
    <Head kicker="1 · ENTEGRASYON" title="Kurulum adımları" />
    <Bullets num top={280} size={34} gap={26} step={26} items={[
      "/init çalıştırın::Claude derleme sistemini, testleri ve kod kalıplarını tarayıp başlangıç CLAUDE.md'sini üretir",
      'Dosyayı kısaltın::sadece koddan çıkarılamayanlar kalsın: komutlar, mimari kararlar, "şunu yapma" kuralları',
      'Güvenli komutları izin listesine ekleyin::npm run lint, git commit… her adımda onay vermeyin',
      "\"Her zaman\" işlerini hook'a taşıyın::kesin engel için PreToolUse hook'u",
      "Prosedürleri skill'e taşıyın::klasöre özel kurallar .claude/rules/ altına",
      '/context ile doğrulayın::eski ve çelişen kuralları düzenli temizleyin',
    ]} />
  </>)},
  {sec: 24, el: () => (<>
    <Head kicker="1 · ENTEGRASYON" title="Örnek CLAUDE.md iskeleti" />
    <Code title="CLAUDE.md" top={270} width={900} size={30} text={'# Proje adı\n\n## Komutlar\n- Test: `npm test`\n- Lint: `npm run lint`\n\n## Mimari\n- API handler\'ları `src/api/handlers/` altında\n\n## Kurallar\n- Yeni özellik için test yaz\n- Git akışı: @docs/git-instructions.md'} />
    <div style={{position: 'absolute', left: 1080, right: 120, top: 300}}>
      <Card d={150} color={GOLD} title="@ ile içe aktarma" body="@yol/dosya.md başka dosyaları ekler (en fazla dört kademe)." />
      <div style={{height: 26}} />
      <Card d={180} color={BLUE} title="AGENTS.md" body="Ekibiniz AGENTS.md kullanıyorsa CLAUDE.md içine @AGENTS.md yazın; Claude Code onu kendiliğinden okumaz." />
    </div>
  </>)},
  {sec: 30, el: () => (<>
    <Head kicker="2 · VS CODE" title="Eklentinin avantajları" />
    <Grid cols={4} top={270} gap={22}>
      {[
        ['Diff ile inceleme', 'Her düzenleme yan yana; kabul et, reddet, düzenle.'],
        ['Plan modu', '/plan: plan Markdown olarak açılır, satır içi yorum.'],
        ['Otomatik bağlam', 'Seçili kod gider; Alt+K ile @dosya.ts#5-10.'],
        ['Checkpoint', 'Kodu bir mesajın anına geri al ya da çatalla.'],
        ['Paralel konuşmalar', 'Her sekme ayrı bağlam; bulut oturumları devam eder.'],
        ['Arayüzden yönetim', "/plugins, /mcp, hook'lar, izinler, hafıza."],
        ['Tanılama', 'Problems panelindeki hatalar Claude\'a okunur.'],
        ['Tarayıcı', 'Claude in Chrome ile @browser: localhost testi.'],
      ].map(([t, b], i) => <Card key={i} d={24 + i * 12} color={[CORAL, BLUE, TEAL, GOLD][i % 4]} title={t} body={b} h={250} />)}
    </Grid>
    <Foot d={150} text="Gereksinim: VS Code 1.94+ ve ücretli Claude aboneliği (Pro, Max, Team, Enterprise) ya da Claude Console hesabı." />
  </>)},
  {sec: 22, el: () => (<>
    <Head kicker="2 · VS CODE" title="Eklenti mi, CLI mı?" />
    <Table top={280} size={36} widths="1.4fr 1fr 1.4fr" head={['ÖZELLİK', 'CLI', 'VS CODE EKLENTİSİ']} rows={[
      ["Komutlar ve skill'ler", 'Tümü', 'Bir alt küme (/ yazınca)'],
      ['MCP yapılandırması', 'Evet', 'Evet (/mcp)'],
      ['Checkpoint', 'Evet', 'Evet'],
      ['! ile bash kısayolu', 'Evet', 'Hayır'],
      ['Tab tamamlama', 'Evet', 'Hayır'],
    ]} />
    <Foot d={110} text="İkisi aynı konuşma geçmişini paylaşır. Güvenmediğiniz projelerde Restricted Mode ve Manuel mod kullanın: otomatik düzenleme settings.json / tasks.json'a dokunabilir." />
  </>)},
  {sec: 32, el: () => (<>
    <Head kicker="3 · EKLENTİLER" title="Kurulması önerilenler" />
    <Table top={260} size={27} widths="0.9fr 1.3fr 1.6fr" mono={2} head={['EKLENTİ', 'NE İŞE YARAR', 'KURULUM']} rows={[
      ['code-review', "PR'ı birden çok ajanla inceler", '/plugin install code-review@claude-plugins-official'],
      ['commit-commands', 'Commit, push ve PR komutları', '/plugin install commit-commands@claude-plugins-official'],
      ['feature-dev', 'Keşif, tasarım, inceleme ajanlarıyla geliştirme', '/plugin install feature-dev@claude-plugins-official'],
      ['frontend-design', 'Üretim kalitesinde arayüz kodu', '/plugin install frontend-design@claude-plugins-official'],
      ['hookify', 'İstenmeyen davranışı Markdown kurallarıyla engeller', '/plugin install hookify@claude-plugins-official'],
      ['Superpowers', 'TDD, hata ayıklama, planla-uygula skill\'leri (topluluk)', '/plugin marketplace add obra/superpowers-marketplace'],
      ['Context7 (MCP)', 'Güncel, sürüme özel kütüphane dokümanı', 'claude mcp add --transport http context7 https://mcp.context7.com/mcp'],
      ['GitHub', 'Issue, PR ve depo işlemleri', 'gh CLI (en ucuz) veya GitHub uzak MCP'],
    ]} />
  </>)},
  {sec: 22, el: () => (<>
    <Head kicker="3 · EKLENTİLER" title="Üç kural" />
    <Grid cols={3} top={320} gap={30}>
      <Card d={24} title="Az ama seçili" h={420} body="Her eklenti ve MCP bağlama yük bindirir. /usage neyin ne kadar yaktığını, claude plugin details <ad> bağlam maliyetini gösterir." />
      <Card d={54} color={GOLD} title="Kurmadan önce okuyun" h={420} body="Hook'lar ve MCP sunucuları makinenizde komut çalıştırabilir. Topluluk eklentilerinin kaynağını inceleyin; resmi marketplace'ten başlayın." />
      <Card d={84} color={TEAL} title="Ekiple paylaşın" h={420} body="Proje kapsamında kurulan eklentiler depoyu klonlayan herkese ulaşır; yeni üyenin kurulumu kısalır." />
    </Grid>
  </>)},
  {sec: 34, el: () => (<>
    <Head kicker="TEMEL KAVRAMLAR" title="MCP, hook, subagent, skill" />
    <Grid cols={4} top={270} gap={22}>
      {[
        ['MCP sunucusu', 'Claude\'u dış araç ve verilere bağlar. Veri saklamaz, her çağrıda canlı sorgu.', 'claude mcp add · /mcp', 'Dış sisteme erişim gerektiğinde', BLUE],
        ['Hook', 'Yaşam döngüsünün bir anında otomatik komut çalıştırır; kesin çalışır.', 'settings.json + .claude/hooks/', '"Her zaman şunu yap / yapma" kuralları', CORAL],
        ['Subagent', 'Ayrı bağlamda çalışan uzman; ana sohbete yalnızca özet döner.', '.claude/agents/ad.md · /agents', 'Gürültülü, ağır okuma işleri', TEAL],
        ['Skill', 'Gerektiğinde yüklenen adım adım prosedür.', '.claude/skills/ad/SKILL.md', 'Tekrar eden çok adımlı işler', GOLD],
      ].map(([t, b, w, n, c], i) => (
        <In key={i} d={24 + i * 22} style={{boxSizing: 'border-box', height: 620, padding: '28px 26px', borderRadius: 18,
          background: 'rgba(255,255,255,0.045)', border: '1px solid rgba(255,255,255,0.09)', borderTop: `5px solid ${c}`}}>
          <div style={{color: 'white', fontFamily: SERIF, fontSize: 36, fontWeight: 700}}>{t}</div>
          <div style={{color: INK, fontFamily: SANS, fontSize: 25, lineHeight: 1.42, marginTop: 16}}>{b}</div>
          <div style={{color: DIM, fontFamily: SANS, fontSize: 20, marginTop: 26, letterSpacing: 2}}>NEREDE</div>
          <div style={{color: TEAL, fontFamily: MONO, fontSize: 20, marginTop: 6}}>{w}</div>
          <div style={{color: DIM, fontFamily: SANS, fontSize: 20, marginTop: 22, letterSpacing: 2}}>NE ZAMAN</div>
          <div style={{color: GOLD, fontFamily: SANS, fontSize: 24, marginTop: 6}}>{n}</div>
        </In>
      ))}
    </Grid>
  </>)},
  {sec: 26, el: () => (<>
    <Head kicker="MCP" title="Bilgi tutmaz, köprü kurar" />
    <Node x={330} y={520} label="Claude" sub='"kaç kullanıcı var?"' d={20} />
    <Arrow x1={500} y1={520} x2={780} y2={520} d={40} label="istek" />
    <Node x={960} y={520} label="MCP sunucusu" sub="canlı sorgu" color={BLUE} d={56} />
    <Arrow x1={1130} y1={470} x2={1420} y2={360} d={76} />
    <Arrow x1={1130} y1={520} x2={1420} y2={520} d={86} />
    <Arrow x1={1130} y1={570} x2={1420} y2={680} d={96} />
    <Node x={1590} y={340} w={300} label="Veritabanı" color={TEAL} d={90} />
    <Node x={1590} y={520} w={300} label="GitHub" color={TEAL} d={100} />
    <Node x={1590} y={700} w={300} label="Güncel doküman" color={TEAL} d={110} />
    <Foot d={140} text="Sonuç yalnızca o an bağlama girer; oturum bitince saklanmaz. Veritabanı MCP'sine salt okunur kullanıcı verin; git için MCP şart değil." />
  </>)},
  {sec: 32, el: () => (<>
    <Head kicker="HOOK" title="Örnek: commit'ten önce build" />
    <Node x={300} y={440} w={300} label="Claude" sub="git commit ister" d={18} />
    <Arrow x1={455} y1={440} x2={640} y2={440} d={34} />
    <Node x={800} y={440} w={300} label="PreToolUse" sub="matcher: Bash" color={GOLD} d={46} />
    <Arrow x1={955} y1={440} x2={1140} y2={440} d={62} />
    <Node x={1300} y={440} w={300} label="Betik" sub="npm run build" color={BLUE} d={74} />
    <Arrow x1={1460} y1={400} x2={1620} y2={330} d={92} color={TEAL} />
    <Arrow x1={1460} y1={480} x2={1620} y2={560} d={100} color="#ff6b5f" />
    <In d={100} style={{position: 'absolute', left: 1630, top: 280, color: TEAL, fontFamily: SANS, fontSize: 28, fontWeight: 700}}>exit 0 → izin</In>
    <In d={108} style={{position: 'absolute', left: 1630, top: 545, color: '#ff6b5f', fontFamily: SANS, fontSize: 28, fontWeight: 700, width: 260}}>exit 2 → engel<br /><span style={{fontSize: 21, fontWeight: 400, color: INK}}>mesaj Claude'a gider</span></In>
    <Code d={130} title=".claude/settings.json" left={120} top={640} width={1200} size={22} speed={3} text={'{ "hooks": { "PreToolUse": [ { "matcher": "Bash",\n    "hooks": [ { "type": "command",\n      "command": ".claude/hooks/build-before-commit.sh" } ] } ] } }'} />
    <In d={180} style={{position: 'absolute', left: 1380, right: 120, top: 680, color: DIM, fontFamily: SANS, fontSize: 23, lineHeight: 1.45}}>
      Sadece Claude'un komutlarında çalışır; elle atılan commit için .git/hooks/pre-commit. Güvenlik hook'larında exit 2 kullanın.</In>
  </>)},
  {sec: 28, el: () => (<>
    <Head kicker="SUBAGENT · SKILL" title="Birer Markdown dosyası" />
    <Code d={20} title=".claude/agents/code-reviewer.md" left={120} top={270} width={820} size={26} speed={2.4}
      text={'---\nname: code-reviewer\ndescription: Değişiklikleri güvenlik ve\n  okunabilirlik açısından inceler.\ntools: Read, Grep, Glob\n---\nSen titiz bir kod inceleyicisin.\nHataları, eksik testleri ve\ngüvenlik risklerini listele.'} />
    <Code d={60} title=".claude/skills/release/SKILL.md" left={980} top={270} width={820} size={26} speed={2.4}
      text={'---\nname: release\ndescription: Yeni sürüm çıkarırken kullan.\n---\n1. CHANGELOG.md dosyasını güncelle\n2. Testleri çalıştır\n3. Sürüm etiketini oluştur'} />
    <Foot d={170} text="description alanı önemlidir: Claude işi ne zaman devredeceğine ona bakarak karar verir. Skill /ad ile de çağrılır; ikisi de git ile ekibe yayılır." />
  </>)},
  {sec: 30, el: () => {
    const layers = [
      ['1 · Yerleşik hafıza (ücretsiz, önce bunu)', 'CLAUDE.md · otomatik hafıza (MEMORY.md: ilk 200 satır / 25 KB) · depo haritası · .claude/rules/', GOLD],
      ['2 · Hafıza eklentisi', 'claude-mem: oturumları hook\'larla kaydeder, sıkıştırır, sonraki oturuma geri verir', CORAL],
      ['3 · Kod haritası ve semantik arama', 'Serena · claude-context · CodeGraph: kod tabanını önceden indeksler', BLUE],
    ];
    return (<>
      <Head kicker="4 · HAFIZA" title="Her oturumda baştan taramasın" />
      {layers.map(([t, b, c], i) => (
        <In key={i} d={30 + i * 30} x={-40} style={{position: 'absolute', left: 120 + i * 70, right: 120 + (2 - i) * 70, top: 300 + i * 190,
          padding: '28px 34px', borderRadius: 18, background: `${c}14`, border: `2px solid ${c}`}}>
          <div style={{color: 'white', fontFamily: SERIF, fontSize: 36, fontWeight: 700}}>{t}</div>
          <div style={{color: INK, fontFamily: SANS, fontSize: 26, marginTop: 10, lineHeight: 1.4}}>{b}</div>
        </In>
      ))}
      <Foot d={150} text="En ucuz katmandan başlayın. claude-mem'in faydası aynı kod tabanında günlerce süren işlerde belirginleşir." />
    </>);
  }},
  {sec: 30, el: () => (<>
    <Head kicker="4 · HAFIZA" title="Kod haritası araçları" />
    <Table top={280} size={31} widths="0.8fr 1.5fr 1.7fr" mono={2} head={['ARAÇ', 'NASIL ÇALIŞIR', 'KURULUM NOTU']} rows={[
      ['Serena', 'Dil sunucuları (LSP) üzerinden sembol seviyesinde bulma ve düzenleme; MCP sunucusu', 'uvx --from git+https://github.com/oraios/serena serena start-mcp-server'],
      ['claude-context', 'Kodu vektör veritabanına indeksler, anlamsal arama', 'claude mcp add claude-context -- npx @zilliz/claude-context-mcp@latest'],
      ['CodeGraph', 'Yerel SQLite içinde sembol ve çağrı grafiği, artımlı güncelleme', 'npx @colbymchenry/codegraph · codegraph init -i'],
    ]} />
    <Foot d={120} text={'Dürüst not: "%59 daha az token" gibi rakamlar yazarların kendi ölçümleri. Büyük depolarda deneyin, kendi projenizde önce/sonra /usage ile ölçün.'} />
  </>)},
  {sec: 32, el: () => (<>
    <Head kicker="EN İYİ PRATİKLER" title="Bağlamı korumak, en önemli kaynağı korumaktır" />
    <Bullets top={290} size={32} gap={20} step={18} items={[
      'Keşfet, planla, uygula, commit et::plan modunda (Shift+Tab / /plan) Claude okur ama değiştirmez',
      'Doğrulama yolu verin::örnek testler, ekran görüntüsü karşılaştırması',
      'Açık ve spesifik yazın::@dosya ile gösterin, log\'u cat error.log | claude ile verin',
      'Bağlamı izleyin::/context, /usage; işler arasında /clear, uzayan işte /compact',
      "Gürültülü işi subagent'a verin::log analizi, bağımlılık ve doküman tarama",
      'CLI araçlarını kullanın::gh, aws, gcloud — en bağlam dostu yol',
      'Geri alma yolunuz olsun::checkpoint, git worktree',
      "Kuralı doğru yere koyun::\"her zaman\" kuralı CLAUDE.md'de değil hook'ta durur",
    ]} />
  </>)},
  {sec: 22, el: () => (<>
    <Head kicker="GÜVENLİK VE KONTROL" title="İzin modları" />
    <Grid cols={4} top={320} gap={24}>
      <Card d={24} color={TEAL} title="Manual" h={360} body="Dosya düzenleme ve çoğu kabuk komutundan önce sorar. Güvenmediğiniz kodda bunu kullanın." />
      <Card d={44} color={BLUE} title="Plan" h={360} body="Önce plan; onaydan sonra değişiklik." />
      <Card d={64} color={GOLD} title="Edit automatically" h={360} body="Düzenlemeleri sormadan yapar." />
      <Card d={84} title="Auto" h={360} body="Bir sınıflandırıcı çoğu eylemi sizin yerinize inceler. Pro, Max ve Team'de başlangıç modu." />
    </Grid>
    <Foot d={130} text="Güvenmediğiniz kodda Manual mod + Restricted Mode. /sandbox, Bash komutlarının korumalı çalışıp çalışmadığını gösterir." />
  </>)},
  {sec: 22, el: () => {
    const f = useCurrentFrame();
    const steps = ['Keşfet', 'Planla', 'Uygula', 'Doğrula', 'Commit'];
    const cx = 960, cy = 590, R = 300;
    const active = Math.floor(Math.max(0, f - 40) / 36) % steps.length;
    return (<>
      <Head kicker="GÜNLÜK AKIŞ" title="Döngü" />
      <svg width={1920} height={1080} style={{position: 'absolute'}}>
        <circle cx={cx} cy={cy} r={R} fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth={3} strokeDasharray="10 12"
          transform={`rotate(${f * 0.3} ${cx} ${cy})`} />
      </svg>
      {steps.map((s, i) => {
        const a = -Math.PI / 2 + (i * 2 * Math.PI) / steps.length;
        const on = i === active && f > 40;
        return (
          <In key={i} d={20 + i * 10} style={{position: 'absolute', left: cx + R * Math.cos(a) - 130, top: cy + R * Math.sin(a) - 55, width: 260, height: 110,
            borderRadius: 55, display: 'flex', alignItems: 'center', justifyContent: 'center', background: on ? CORAL : 'rgba(255,255,255,0.06)',
            border: `2px solid ${on ? CORAL : 'rgba(255,255,255,0.18)'}`, boxShadow: on ? `0 0 40px ${CORAL}` : 'none',
            color: 'white', fontFamily: SERIF, fontSize: 38, fontWeight: 700}}>{s}</In>
        );
      })}
      <In d={70} style={{position: 'absolute', left: cx - 260, width: 520, top: cy - 40, textAlign: 'center', color: DIM, fontFamily: SANS, fontSize: 26, lineHeight: 1.4}}>
        Farkı tek cümleyle anlatabiliyorsanız planı atlayın.</In>
    </>);
  }},
  {sec: 32, el: () => (<>
    <Head kicker="YOL HARİTASI" title="Asıl farkı alışkanlıklar yaratır" />
    <Grid cols={4} top={280} gap={20}>
      {[
        ['Önce spesifikasyon', 'Kullanıcı akışları, veri modeli, kapsam dışı; plan modunda birlikte yazın.'],
        ['Test disiplini', 'TDD, her görevde test, CI\'da otomatik test.'],
        ['Kodu okuyup anlamak', 'Her diff\'i okuyun; mimari kararları siz verin.'],
        ['Güvenlik', 'Ödeme sağlayıcısı, .env, KVKK/GDPR, prompt injection.'],
        ['Git disiplini', 'Küçük commit\'ler, özellik başına branch, worktree.'],
        ['Otomasyon', 'claude -p, GitHub Actions, Agent SDK, kendi plugin\'iniz.'],
        ['Maliyet', 'Kısa işte hafif, zor tasarımda güçlü model; /usage.'],
        ['Sınırları tanımak', 'Uydurma API, eski bilgi, unutma; kuralı CLAUDE.md\'ye yazın.'],
      ].map(([t, b], i) => <Card key={i} d={24 + i * 12} color={[CORAL, BLUE, TEAL, GOLD][i % 4]} title={`${i + 1}. ${t}`} body={b} h={290} />)}
    </Grid>
  </>)},
  {sec: 26, el: () => (<>
    <Head kicker="ÖNERİLEN ÖĞRENME SIRASI" title="Araçlar disiplinin üstüne eklenir" />
    <Bullets num top={300} size={38} gap={34} step={28} items={[
      'CLAUDE.md, plan modu ve testlerle küçük bir parçayı bitirin (ürün listesi, sepet)',
      'Hook (build ve test zorunluluğu) ve izin listesini ekleyin',
      'Bir subagent (kod inceleyici) ve bir skill ("yeni ürün ekleme") yazın',
      "MCP'leri bağlayın: GitHub, Context7, veritabanı",
      "Paralel worktree'ler, CI entegrasyonu ve Agent SDK",
    ]} />
  </>)},
  {sec: 30, el: () => (<>
    <Head kicker="SORULAR" title="Gelebilecek sorular" />
    <Grid cols={2} top={290} gap={26}>
      <Card d={24} color={BLUE} title="Kodum eğitimde kullanılıyor mu?" h={240} body="Resmi dokümana göre Claude Code kodu yardım için işler, model eğitiminde kullanmaz (Data and privacy)." />
      <Card d={48} color={GOLD} title="Ücretsiz mi?" h={240} body="VS Code eklentisi ücretli bir abonelik (Pro, Max, Team, Enterprise) ya da Claude Console hesabı ister." />
      <Card d={72} title="Kurallara hep uyar mı?" h={240} body="Hayır. CLAUDE.md bağlamdır; kesin engeller için hook kullanılır." />
      <Card d={96} color={TEAL} title="Hafıza eklentisi şart mı?" h={240} body="Hayır. Önce CLAUDE.md ve otomatik hafıza; eklenti uzun soluklu projelerde." />
    </Grid>
  </>)},
  {sec: 14, el: () => (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', flexDirection: 'column'}}>
      <In d={8}><div style={{color: 'white', fontFamily: SERIF, fontSize: 76, fontWeight: 700, textAlign: 'center', lineHeight: 1.15}}>
        Modeli değil,<br />projeyi hazırlayın.</div></In>
      <In d={40}><div style={{color: GOLD, fontFamily: SANS, fontSize: 32, marginTop: 40, textAlign: 'center', maxWidth: 1300, lineHeight: 1.45}}>
        Araçlar tek başına değil, disiplinin üstüne eklenince değer üretir.</div></In>
      <In d={80}><div style={{color: DIM, fontFamily: SANS, fontSize: 22, marginTop: 60, textAlign: 'center', maxWidth: 1500, lineHeight: 1.6}}>
        Kaynaklar: Claude Code dokümanları (VS Code · Memory · Best practices · Plugins) · claude-plugins-official · superpowers ·
        claude-mem · serena · claude-context · codegraph · context7 · awesome-claude-code — araştırma tarihi 14 Kasım 2026</div></In>
    </AbsoluteFill>
  )},
];

export const SUNUM_FRAMES = SCENES.reduce((n, s) => n + Math.round(s.sec * FPS), 0);

export const Sunum: React.FC = () => {
  let at = 0;
  return (
    <AbsoluteFill style={{backgroundColor: '#06070b'}}>
      <Back />
      {SCENES.map((s, i) => {
        const len = Math.round(s.sec * FPS);
        const from = at;
        at += len;
        const El = s.el;
        return <Sequence key={i} from={from} durationInFrames={len}><Scene len={len}><El len={len} /></Scene></Sequence>;
      })}
      <SlideNo />
    </AbsoluteFill>
  );
};

const SlideNo: React.FC = () => {
  const f = useCurrentFrame();
  let at = 0, k = 0;
  for (let i = 0; i < SCENES.length; i++) { const len = Math.round(SCENES[i].sec * FPS); if (f >= at) k = i; at += len; }
  return <div style={{position: 'absolute', right: 60, bottom: 40, color: DIM, fontFamily: SANS, fontSize: 20, letterSpacing: 2}}>
    {k + 1} / {SCENES.length}</div>;
};
