"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const items = [
  { href: "/", label: "首页" },
  { href: "/dashboard", label: "看板" },
  { href: "/analysis/new", label: "新建分析" },
  { href: "/analysis/demo-task", label: "分析详情" },
  { href: "/reports/demo-task", label: "报告" },
];

export function Navigation({ compact = false }: { compact?: boolean }) {
  const pathname = usePathname();

  return (
    <nav
      className={
        compact
          ? "flex gap-2 overflow-x-auto"
          : "mt-6 flex flex-col gap-1"
      }
    >
      {items.map((item) => {
        const isActive =
          item.href === "/" ? pathname === item.href : pathname.startsWith(item.href);

        return (
          <Link
            className={[
              "rounded-md px-3 py-2 text-sm font-medium transition",
              compact ? "shrink-0" : "",
              isActive
                ? "bg-sky-50 text-sky-800"
                : "text-muted hover:bg-slate-100 hover:text-foreground",
            ].join(" ")}
            href={item.href}
            key={item.href}
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
