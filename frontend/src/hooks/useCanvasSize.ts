import { useEffect, useState } from 'react';

export function useCanvasSize(
  ref: React.RefObject<HTMLElement | null>,
  defaultWidth = 1080,
  baseHeight = 320,
) {
  const [size, setSize] = useState({ width: defaultWidth, height: baseHeight, dpr: 1 });

  useEffect(() => {
    const el = ref.current;
    if (!el) return;

    const update = () => {
      const rect = el.getBoundingClientRect();
      const width = Math.max(240, Math.round(rect.width || defaultWidth));
      const dpr = Math.min(2.5, Math.max(1, window.devicePixelRatio || 1));
      const height = width < 480 ? Math.round(baseHeight * 0.8) : baseHeight;
      setSize((prev) =>
        prev.width === width && prev.height === height && prev.dpr === dpr
          ? prev
          : { width, height, dpr },
      );
    };

    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    window.addEventListener('resize', update);
    return () => {
      ro.disconnect();
      window.removeEventListener('resize', update);
    };
  }, [ref, defaultWidth, baseHeight]);

  return size;
}
