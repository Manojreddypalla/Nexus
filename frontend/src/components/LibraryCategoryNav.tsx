import { Heart, Library } from "lucide-react";
import { NavLink } from "react-router-dom";

export function LibraryCategoryNav({ category }: { category: "gaming" | "watch" | "read" }) {
  const labels = {
    gaming: ["All Games", "Favorite Games"],
    watch: ["All Media", "Favorite Movies & Shows"],
    read: ["All Books", "Favorite Books"],
  }[category];
  return <nav aria-label={`${category} library`} className="flex flex-wrap gap-2">
    {[{ to: `/${category}/all`, label: labels[0], icon: Library }, { to: `/${category}/favorites`, label: labels[1], icon: Heart }].map(({ to, label, icon: Icon }) =>
      <NavLink key={to} to={to} className={({ isActive }) => `inline-flex min-h-[44px] items-center gap-2 rounded-xl border px-3 text-xs font-medium ${isActive ? "border-indigo-500/40 bg-indigo-500/15 text-indigo-200" : "border-zinc-800 text-zinc-400 hover:text-white"}`}>
        <Icon className="h-4 w-4" />{label}
      </NavLink>)}
  </nav>;
}
