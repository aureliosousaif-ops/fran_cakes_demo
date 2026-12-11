import { prisma } from "@/lib/prisma";
import Link from "next/link";

export const dynamic = "force-dynamic";

export default async function CatalogoPage() {
  let products: any[] = [];
  try {
    products = await prisma.product.findMany({
      where: { isAvailable: true },
      include: { category: true },
      orderBy: { createdAt: "desc" },
    });
  } catch (e) {
    products = [];
  }

  return (
    <main className="min-h-screen bg-[#FAF7F4] text-[#5B3A38] p-8">
      <div className="max-w-6xl mx-auto">
        <h1 className="text-4xl font-serif mb-2">Cardápio</h1>
        <p className="text-gray-600 mb-8">Produtos disponíveis (demo).</p>
        {products.length === 0 ? (
          <div className="rounded-2xl border border-[#e8ddd8] bg-white p-8 text-center text-gray-600">
            Nenhum produto cadastrado ainda. Configure o banco e rode migrations/seed.
          </div>
        ) : (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {products.map((p) => (
              <div key={p.id} className="rounded-2xl border border-[#e8ddd8] bg-white overflow-hidden">
                <div className="h-48 bg-[#F3E8E9] flex items-center justify-center text-[#C17A88]">
                  {p.imageUrl ? <img src={p.imageUrl} alt={p.name} className="w-full h-full object-cover" /> : "Sem imagem"}
                </div>
                <div className="p-5">
                  <h2 className="text-xl font-serif">{p.name}</h2>
                  {p.shortDescription && <p className="mt-2 text-sm text-gray-600">{p.shortDescription}</p>}
                  <p className="mt-4 text-lg font-semibold">R$ {Number(p.price).toFixed(2)}</p>
                </div>
              </div>
            ))}
          </div>
        )}
        <div className="mt-10">
          <Link href="/" className="text-[#C17A88] underline">← Voltar</Link>
        </div>
      </div>
    </main>
  );
}
