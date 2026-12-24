import {
  Accessibility,
  ArrowRight,
  Bell,
  BookOpen,
  BrainCircuit,
  Briefcase,
  CalendarCheck,
  CalendarDays,
  Camera,
  Car,
  ChartScatter,
  Check,
  ChevronDown,
  CircleAlert,
  CircleCheck,
  CircleUserRound,
  Clock,
  CreditCard,
  Crown,
  Dices,
  Languages,
  Info,
  List,
  LogOut,
  Map,
  Maximize,
  Minimize,
  MessageSquareText,
  Minus,
  Moon,
  Pencil,
  Plus,
  Route,
  Search,
  Send,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Sun,
  Trash2,
  Upload,
  User,
  X,
  Zap,
  type LucideIcon,
} from 'lucide-react';

/** The only place that names icons of the library, so the whole app shares one set. */
const ICONS = {
  map: Map,
  bookings: CalendarCheck,
  schedule: CalendarDays,
  admin: ShieldCheck,
  sun: Sun,
  moon: Moon,
  user: User,
  profile: CircleUserRound,
  logout: LogOut,
  clock: Clock,
  close: X,
  plus: Plus,
  minus: Minus,
  fullscreen: Maximize,
  exitFullscreen: Minimize,
  info: Info,
  bell: Bell,
  route: Route,
  list: List,
  chat: MessageSquareText,
  send: Send,
  camera: Camera,
  assistant: Sparkles,
  edit: Pencil,
  trash: Trash2,
  upload: Upload,
  check: Check,
  arrow: ArrowRight,
  chevron: ChevronDown,
  success: CircleCheck,
  error: CircleAlert,
  payment: CreditCard,
  // the 7 AI areas
  search: Search,
  knowledge: BookOpen,
  uncertainty: Dices,
  optimization: SlidersHorizontal,
  machine_learning: ChartScatter,
  neural_networks: BrainCircuit,
  nlp: Languages,
  // spots
  car: Car,
  crown: Crown,
  accessible: Accessibility,
  briefcase: Briefcase,
  charging: Zap,
} satisfies Record<string, LucideIcon>;

export type IconName = keyof typeof ICONS;

const STROKE_WIDTH = 2;

interface Props {
  name: IconName;
  className?: string;
  /** Only inside another SVG, such as the map: the place and size in its units. */
  x?: number;
  y?: number;
  size?: number | string;
}

/** Decorative: the button or link around it needs its own text or aria-label. */
export function Icon({ name, className = 'size-5', ...place }: Props) {
  const Drawing = ICONS[name];
  return (
    <Drawing
      {...place}
      strokeWidth={STROKE_WIDTH}
      aria-hidden="true"
      className={`shrink-0 ${className}`}
    />
  );
}
