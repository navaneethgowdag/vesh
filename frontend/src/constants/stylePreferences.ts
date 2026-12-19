import { GraduationCap, Briefcase, Layers, Heart, Sparkles, Calendar, Sliders } from 'lucide-react';
export const OCCUPATION_OPTIONS = [
  {
    id: 'student',
    label: 'Student',
    icon: GraduationCap,
    desc: 'College, university, or high school campus life',
  },
  {
    id: 'working_professional',
    label: 'Working Professional',
    icon: Briefcase,
    desc: 'Corporate, tech, healthcare, or office environments',
  },
  {
    id: 'freelancer',
    label: 'Freelancer / Consultant',
    icon: Layers,
    desc: 'Flexible schedule, hybrid client meetings & remote work',
  },
  {
    id: 'homemaker',
    label: 'Homemaker',
    icon: Heart,
    desc: 'Comfort-first daily routines and family management',
  },
  {
    id: 'job_seeker',
    label: 'Job Seeker',
    icon: Sparkles,
    desc: 'Preparing for interviews, networking, and career transitions',
  },
  {
    id: 'other',
    label: 'Other',
    icon: Calendar,
    desc: 'Unique lifestyle, artistic, or custom daily routines',
  },
  {
    id: 'prefer_not_to_say',
    label: 'Prefer not to say',
    icon: Sliders,
    desc: 'Keep styling general without lifestyle specifics',
  },
];

export const STYLE_AESTHETICS = [
  { id: 'Minimalist', label: 'Minimalist', desc: 'Clean silhouettes, neutral tones & uncluttered tailoring' },
  {
    id: 'Classic',
    label: 'Classic / Timeless',
    desc: 'Structured essentials, enduring cuts & refined polish',
  },
  {
    id: 'Smart casual',
    label: 'Smart Casual',
    desc: 'Chinos, blazers, polos & polished everyday versatility',
  },
  { id: 'Casual', label: 'Casual / Effortless', desc: 'Everyday comfort, quality denim & relaxed basics' },
  {
    id: 'Streetwear',
    label: 'Streetwear',
    desc: 'Contemporary oversized cuts, statement sneakers & graphic pieces',
  },
  {
    id: 'Traditional Indian',
    label: 'Traditional / Ethnic',
    desc: 'Sarees, kurtas, lehengas & heritage handcrafted textiles',
  },
  { id: 'Bohemian', label: 'Bohemian', desc: 'Flowing drapes, relaxed textures & artisanal flair' },
  { id: 'Sporty', label: 'Athletic / Sporty', desc: 'Active performance wear, joggers & technical fabrics' },
  {
    id: 'Bold',
    label: 'Bold / Statement',
    desc: 'Expressive colors, dramatic cuts & runway-inspired styling',
  },
  {
    id: 'Vintage',
    label: 'Vintage / Retro',
    desc: 'Nostalgic eras, heritage denim & textured throwback pieces',
  },
];

export const COLOR_PALETTES = [
  { name: 'Black', hex: '#18181B' },
  { name: 'White', hex: '#FFFFFF', border: true },
  { name: 'Navy', hex: '#1E3A8A' },
  { name: 'Grey', hex: '#71717A' },
  { name: 'Beige / Khaki', hex: '#D4B996' },
  { name: 'Brown', hex: '#78350F' },
  { name: 'Olive Green', hex: '#4D7C0F' },
  { name: 'Pastels', hex: '#FBCFE8' },
  { name: 'Jewel Tones', hex: '#047857' },
  { name: 'Vibrant / Bright', hex: '#EA580C' },
];

export const OCCASIONS_LIST = [
  'Everyday',
  'College',
  'Office',
  'Business meetings',
  'Presentations',
  'Casual outings',
  'Parties',
  'Dates',
  'Weddings',
  'Festivals',
  'Family gatherings',
  'Gym / Sports',
  'Travel',
  'Interviews',
  'Formal events',
];
