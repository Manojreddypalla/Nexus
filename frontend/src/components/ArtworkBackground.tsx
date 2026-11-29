import { HTMLAttributes, useState } from "react";
import { getCoverGradient } from "../lib/format";
import { resolveMediaUrl } from "../lib/serverConfig";

type Props = HTMLAttributes<HTMLDivElement> & { src?: string | null; title: string };

export function ArtworkBackground({ src, title, className = "", style, children, ...props }: Props) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  return <div {...props} className={`relative isolate overflow-hidden ${className}`} style={{ backgroundImage: getCoverGradient(title), ...style }}>
    {src && src !== failedUrl && <img src={resolveMediaUrl(src)} alt="" loading="lazy" decoding="async" width={400} height={600} onError={() => setFailedUrl(src)} className="absolute inset-0 -z-10 h-full w-full object-cover" />}
    {children}
  </div>;
}
