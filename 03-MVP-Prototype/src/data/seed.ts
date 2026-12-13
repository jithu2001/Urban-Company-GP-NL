import type { AppState, Booking, Professional, ServiceChecklist } from '../types';
import { addDays, today } from '../lib/date';

export const STATE_VERSION = 1;
export const DEMO_CUSTOMER_ID = 'demo_cust_7f3a';

const photo = (p: string) => `https://randomuser.me/api/portraits/${p}.jpg`;

/** Simulated professionals. Names, ratings and counts are fictional demo data. */
export const professionals: Professional[] = [
  { id: 'pro-ramesh', name: 'Ramesh Kumar', photo: photo('men/32'), categoryId: 'ac-appliance', serviceIds: ['ac-service', 'ac-repair', 'washing-machine-repair', 'refrigerator-repair'], rating: 4.86, ratingCount: 1240, experienceYears: 9, jobsCompleted: 3120, languages: ['Kannada', 'Hindi', 'English'], unavailableForDays: 9 },
  { id: 'pro-vikram', name: 'Vikram Shetty', photo: photo('men/75'), categoryId: 'ac-appliance', serviceIds: ['ac-service', 'ac-repair', 'washing-machine-repair', 'refrigerator-repair', 'water-purifier-service'], rating: 4.78, ratingCount: 860, experienceYears: 6, jobsCompleted: 1980, languages: ['Kannada', 'Tulu', 'English'] },
  { id: 'pro-sunita', name: 'Sunita Devi', photo: photo('women/44'), categoryId: 'cleaning', serviceIds: ['bathroom-deep-clean', 'kitchen-deep-clean', 'full-home-deep-clean'], rating: 4.91, ratingCount: 2050, experienceYears: 7, jobsCompleted: 2640, languages: ['Hindi', 'Kannada'] },
  { id: 'pro-irfan', name: 'Mohammed Irfan', photo: photo('men/41'), categoryId: 'cleaning', serviceIds: ['kitchen-deep-clean', 'sofa-cleaning', 'carpet-cleaning', 'full-home-deep-clean', 'bathroom-deep-clean'], rating: 4.83, ratingCount: 1410, experienceYears: 5, jobsCompleted: 1760, languages: ['Hindi', 'Urdu', 'English'] },
  { id: 'pro-kavya', name: 'Kavya Reddy', photo: photo('women/68'), categoryId: 'cleaning', serviceIds: ['bathroom-deep-clean', 'sofa-cleaning', 'carpet-cleaning'], rating: 4.74, ratingCount: 530, experienceYears: 3, jobsCompleted: 720, languages: ['Telugu', 'Kannada', 'English'] },
  { id: 'pro-priya', name: 'Priya Nair', photo: photo('women/65'), categoryId: 'salon-women', serviceIds: ['salon-women-classic', 'salon-women-haircare'], rating: 4.93, ratingCount: 1870, experienceYears: 8, jobsCompleted: 2310, languages: ['Malayalam', 'English', 'Hindi'] },
  { id: 'pro-deepa', name: 'Deepa Gowda', photo: photo('women/12'), categoryId: 'salon-women', serviceIds: ['salon-women-classic', 'salon-women-haircare'], rating: 4.81, ratingCount: 640, experienceYears: 4, jobsCompleted: 910, languages: ['Kannada', 'English'] },
  { id: 'pro-arjun', name: 'Arjun Rao', photo: photo('men/86'), categoryId: 'plumbing', serviceIds: ['tap-leak-repair', 'drain-blockage', 'toilet-repair'], rating: 4.79, ratingCount: 980, experienceYears: 11, jobsCompleted: 2890, languages: ['Kannada', 'Telugu', 'Hindi'] },
  { id: 'pro-joseph', name: 'Joseph Mathew', photo: photo('men/52'), categoryId: 'plumbing', serviceIds: ['tap-leak-repair', 'drain-blockage', 'toilet-repair'], rating: 4.72, ratingCount: 410, experienceYears: 5, jobsCompleted: 760, languages: ['Malayalam', 'English'] },
  { id: 'pro-suresh', name: 'Suresh Babu', photo: photo('men/22'), categoryId: 'electrician', serviceIds: ['switch-socket-repair', 'fan-repair', 'light-fitting', 'electrical-inspection'], rating: 4.84, ratingCount: 1150, experienceYears: 10, jobsCompleted: 3010, languages: ['Kannada', 'Tamil', 'Hindi'] },
  { id: 'pro-manjunath', name: 'Manjunath H', photo: photo('men/62'), categoryId: 'carpentry', serviceIds: ['furniture-repair', 'door-lock-repair', 'furniture-assembly'], rating: 4.77, ratingCount: 720, experienceYears: 12, jobsCompleted: 2240, languages: ['Kannada', 'Hindi'] },
  { id: 'pro-imran', name: 'Imran Khan', photo: photo('men/11'), categoryId: 'salon-men', serviceIds: ['men-haircut', 'men-grooming'], rating: 4.8, ratingCount: 690, experienceYears: 6, jobsCompleted: 1430, languages: ['Hindi', 'Urdu', 'English'] },
  { id: 'pro-ganesh', name: 'Ganesh Pillai', photo: photo('men/91'), categoryId: 'pest-control', serviceIds: ['general-pest-control', 'termite-control', 'bed-bug-control'], rating: 4.76, ratingCount: 520, experienceYears: 8, jobsCompleted: 1650, languages: ['Tamil', 'Kannada', 'English'] },
];

const proById = new Map(professionals.map((p) => [p.id, p]));
export function getPro(id: string): Professional {
  const p = proById.get(id);
  if (!p) throw new Error(`Unknown professional ${id}`);
  return p;
}

/** What the demo customer asked for at the last bathroom clean; prefilled when she books it again. */
const SUNITA_CHECKLIST: ServiceChecklist = {
  priorities: ['Fittings and mirror descaling'],
  preferences: ['Use mild, fragrance-free products', 'Leave floors fully dry'],
  instructions: 'Hard-water stains on the shower glass need extra attention.',
};

function seedBookings(): Booking[] {
  const t = today();
  const b = (id: string, ref: string, serviceId: string, proId: string, daysAgo: number, time: string, price: number, details: string, rating: number, extra: Partial<Booking> = {}): Booking => ({
    id, ref, serviceId, proId, date: addDays(t, -daysAgo), time, status: 'completed', price, details, quantity: 1,
    createdAt: `${addDays(t, -daysAgo - 3)}T10:00:00.000Z`, completedAt: `${addDays(t, -daysAgo)}T14:00:00.000Z`,
    source: 'seed', kind: 'standard', rating, ...extra,
  });
  return [
    b('bk-seed-1', 'UC-DEMO-4821', 'ac-service', 'pro-ramesh', 118, '10:30', 1198, '2 split ACs (bedroom and living room). Outdoor units on the balcony.', 5, { quantity: 2 }),
    b('bk-seed-2', 'UC-DEMO-5307', 'bathroom-deep-clean', 'pro-sunita', 64, '09:00', 1098, '2 bathrooms. Hard-water stains on the shower glass.', 5, { quantity: 2, checklist: SUNITA_CHECKLIST }),
    b('bk-seed-3', 'UC-DEMO-5932', 'salon-women-classic', 'pro-priya', 33, '15:30', 1199, 'Full arms & legs waxing with a fruit cleanup. Prefers low-heat wax.', 5),
    b('bk-seed-4', 'UC-DEMO-6410', 'kitchen-deep-clean', 'pro-irfan', 18, '12:00', 1499, 'L-shaped kitchen, chimney exterior included.', 4),
  ];
}

export function seedState(): AppState {
  return {
    version: STATE_VERSION,
    customer: {
      id: DEMO_CUSTOMER_ID,
      name: 'Ananya Sharma',
      phone: '+91 98XXX XX214',
      city: 'Bengaluru',
      address: { label: 'Home', line: 'Flat 1204, Prestige Lakeside Habitat, Varthur Road, Whitefield, Bengaluru 560087' },
      notifications: { bookingUpdates: true, proAvailability: true, serviceReminders: false },
    },
    bookings: seedBookings(),
    savedProIds: ['pro-sunita', 'pro-priya'],
    notifyRequests: [],
    cart: null,
    assistant: null,
    checklistPrefs: { 'bathroom-deep-clean': SUNITA_CHECKLIST },
  };
}
