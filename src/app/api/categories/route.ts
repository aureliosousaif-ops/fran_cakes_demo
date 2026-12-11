import { NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

export async function GET() {
  try {
    const categories = await prisma.category.findMany({
      where: { isActive: true },
      orderBy: { position: "asc" },
    });
    return NextResponse.json(categories);
  } catch (e) {
    return NextResponse.json({ error: "Erro ao listar categorias" }, { status: 500 });
  }
}
