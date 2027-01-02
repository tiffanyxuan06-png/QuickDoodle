// A few line icons drawn in the same round marker stroke as the doodles. Decorative: always aria-hidden.
function Icon({ children }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">{children}</svg>
  );
}

export const PencilIcon = () => (
  <Icon><path d="M4 20l1.2-4.6L15.8 4.8a2 2 0 0 1 2.9 0l.5.5a2 2 0 0 1 0 2.9L8.6 18.8z" /><path d="M13.5 7l3.5 3.5" /></Icon>
);
export const PhotoIcon = () => (
  <Icon><rect x="3" y="5" width="18" height="14" rx="3" /><circle cx="9" cy="10" r="1.6" /><path d="M4 17l5-4.5 3.5 3 3-2.5L20 17" /></Icon>
);
export const IdeaIcon = () => (
  <Icon><path d="M5 5.5h14a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-7l-4.5 3.5V16.5H5a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2z" /><path d="M8 10.5h8M8 13h5" /></Icon>
);
export const UploadIcon = () => (
  <Icon><path d="M12 15V4M7.5 8.5L12 4l4.5 4.5" /><path d="M4 14v3.5A2.5 2.5 0 0 0 6.5 20h11a2.5 2.5 0 0 0 2.5-2.5V14" /></Icon>
);
export const RainbowIcon = () => (
  <Icon><path d="M3 17a9 9 0 0 1 18 0" /><path d="M7 17a5 5 0 0 1 10 0" /></Icon>
);
export const BorrowIcon = () => (
  <Icon><rect x="4" y="4" width="7" height="7" rx="2" /><rect x="13" y="4" width="7" height="7" rx="2" /><rect x="4" y="13" width="7" height="7" rx="2" /><rect x="13" y="13" width="7" height="7" rx="2" /></Icon>
);
export const UndoIcon = () => (
  <Icon><path d="M9 7L4 12l5 5" /><path d="M4 12h11a5 5 0 0 1 0 10h-2" /></Icon>
);
export const ClearIcon = () => (
  <Icon><path d="M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13" /></Icon>
);
export const PaletteIcon = () => (
  <Icon><path d="M12 3a9 9 0 1 0 0 18c1.5 0 2-1 2-2s-1-2 0-3 3 0 4-1 3-2 3-5a9 9 0 0 0-9-7z" /><circle cx="8" cy="10" r="1.3" /><circle cx="12" cy="7" r="1.3" /><circle cx="16" cy="10" r="1.3" /></Icon>
);
export const FillIcon = () => (
  <Icon><path d="M5 13l7-7 7 7-7 7z" /><path d="M19 15s2 2.4 2 3.5a2 2 0 0 1-4 0c0-1.1 2-3.5 2-3.5z" /></Icon>
);
export const CrayonIcon = () => (
  <Icon><path d="M5 19l2-6 9-9 3 3-9 9z" /><path d="M14 6l3 3" /></Icon>
);
export const EraserIcon = () => (
  <Icon><path d="M7 20h11M4 15l9-9 6 6-7 7H8z" /></Icon>
);
export const HomeIcon = () => (
  <Icon><path d="M3.5 11.5L12 4l8.5 7.5" /><path d="M6 10v9.5h4.5V15h3v4.5H18V10" /></Icon>
);
export const SoundIcon = () => (
  <Icon><path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z" /><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11" /></Icon>
);
export const MuteIcon = () => (
  <Icon><path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z" /><path d="M16 9.5l5 5M21 9.5l-5 5" /></Icon>
);
export const DownloadIcon = () => (
  <Icon><path d="M12 4v11M7.5 10.5L12 15l4.5-4.5" /><path d="M4 16v1.5A2.5 2.5 0 0 0 6.5 20h11a2.5 2.5 0 0 0 2.5-2.5V16" /></Icon>
);
export const StarIcon = () => (
  <Icon><path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.8L12 16.8l-5.2 2.8 1-5.8-4.3-4.1 5.9-.8z" /></Icon>
);
