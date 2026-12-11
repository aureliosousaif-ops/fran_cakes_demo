import Link from "next/link";

export default function Home() {
  return (
    <main className="min-h-screen bg-[#FAF7F4] text-[#5B3A38]">
      <header className="border-b border-[#e8ddd8] bg-white/80">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between">
          <span className="font-serif text-2xl">FranCakes <span className="text-[#C17A88]">Demo</span></span>
          <nav className="flex gap-6 text-sm">
            <Link href="/catalogo" className="hover:text-[#C17A88]">Cardápio</Link>
          </nav>
        </div>
      </header>
      <section className="max-w-6xl mx-auto px-6 py-16">
        <p className="text-sm uppercase tracking-widest text-[#C17A88]">Doceria artesanal</p>
        <h1 className="mt-4 text-5xl md:text-6xl font-serif">Bolos e doces <em className="text-[#C17A88]">que contam histórias</em></h1>
        <p className="mt-6 max-w-xl text-gray-600">Protótipo em Next.js (migração do Django). Catálogo e APIs em construção; configure o banco PostgreSQL e rode as migrations.</p>
        <div className="mt-8 flex gap-4">
          <Link href="/catalogo" className="rounded-full bg-[#C17A88] px-6 py-3 text-white hover:opacity-90">Ver cardápio</Link>
        </div>
      </section>
    </main>
  );
}
