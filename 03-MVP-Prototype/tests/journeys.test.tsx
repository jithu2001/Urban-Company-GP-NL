import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../src/App';
import { StoreProvider } from '../src/state/store';
import { loadState } from '../src/lib/storage';
import { readEvents } from '../src/lib/analytics';

function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <StoreProvider><App /></StoreProvider>
    </MemoryRouter>,
  );
}

async function pickFirstSlot(user: ReturnType<typeof userEvent.setup>) {
  const date = within(screen.getByRole('radiogroup', { name: 'Date' })).getAllByRole('radio').find((b) => !(b as HTMLButtonElement).disabled)!;
  await user.click(date);
  await user.click(within(screen.getByRole('radiogroup', { name: 'Time' })).getAllByRole('radio')[0]!);
}

beforeEach(() => {
  window.scrollTo = () => {};
  Element.prototype.scrollIntoView = () => {};
  // No AI server: every request fails, so the catalogue fallback is used.
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')));
});
afterEach(() => vi.unstubAllGlobals());

it('Journey A: trusted professional → slot → confirm → booking history, persisted', async () => {
  const user = userEvent.setup();
  const { unmount } = renderApp();
  await user.click(screen.getByRole('button', { name: 'Book again with Sunita Devi' }));
  expect(screen.getByLabelText(/Notes for Sunita/)).toHaveValue('2 bathrooms. Hard-water stains on the shower glass.');
  await pickFirstSlot(user);
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  await user.click(screen.getByRole('button', { name: /Confirm booking/ }));
  expect(await screen.findByText('Booking confirmed')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'View my bookings' }));
  expect(screen.getByText('Bathroom Deep Cleaning')).toBeInTheDocument();

  // "Refresh": a new app instance reads the same storage.
  unmount();
  expect(loadState().bookings.filter((b) => b.status === 'upcoming')).toHaveLength(1);
  const names = readEvents().map((e) => e.name);
  expect(names).toEqual(expect.arrayContaining(['home_viewed', 'rebooking_started', 'previous_professional_selected', 'slot_selected', 'booking_confirmed', 'rebooking_completed']));
});

it('Journey A: an unavailable preferred professional is never silently replaced', async () => {
  const user = userEvent.setup();
  renderApp();
  await user.click(screen.getByRole('button', { name: 'Book again with Ramesh Kumar' }));
  expect(screen.getByText(/isn’t available this week/)).toBeInTheDocument();
  expect(screen.getByText('Ramesh Kumar')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Notify me when available' }));
  expect(screen.getByRole('button', { name: /We’ll notify you/ })).toBeDisabled();
  expect(readEvents().map((e) => e.name)).toEqual(expect.arrayContaining(['preferred_professional_unavailable', 'availability_notification_requested']));
});

it('Journey B: describe issues → confirm only selected services → book each → history', async () => {
  const user = userEvent.setup();
  renderApp();
  await user.type(screen.getByLabelText('Describe what needs attention at home'), 'AC not cooling, kitchen tap leaking and sofa needs cleaning');
  await user.click(screen.getByRole('button', { name: 'Find services' }));
  expect(await screen.findByText('Catalogue match (offline mode)')).toBeInTheDocument();
  const list = screen.getByRole('list', { name: 'Recommended services' });
  expect(within(list).getAllByRole('checkbox')).toHaveLength(3);

  // Recommendation confirmation: untick one, remove one, continue with the rest.
  await user.click(screen.getByRole('checkbox', { name: 'Include Sofa Cleaning' }));
  const tapCard = screen.getByText('Tap & Leak Repair').closest('li')!;
  await user.click(within(tapCard).getByRole('button', { name: /Remove/ }));
  await user.click(screen.getByRole('button', { name: 'Continue with 1 service' }));

  expect(loadState().cart!.items.map((i) => i.serviceId)).toEqual(['ac-repair']);
  await user.click(screen.getByRole('link', { name: /Choose a professional/ }));
  await user.click(screen.getByRole('button', { name: 'Choose Vikram Shetty' }));
  await pickFirstSlot(user);
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  await user.click(screen.getByRole('button', { name: /Confirm booking/ }));
  expect(await screen.findByText('Booking confirmed')).toBeInTheDocument();

  const ai = loadState().bookings.filter((b) => b.source === 'ai');
  expect(ai.map((b) => b.serviceId)).toEqual(['ac-repair']);
  const names = readEvents().map((e) => e.name);
  expect(names).toEqual(expect.arrayContaining(['household_issues_submitted', 'services_recommended', 'recommendation_removed', 'recommendation_accepted', 'multi_service_booking_started', 'alternative_professional_selected', 'booking_confirmed']));
  expect(names.filter((n) => n === 'recommendation_accepted')).toHaveLength(1);
});

it('Checklist: smart rebooking prefills saved preferences; an out-of-scope request suggests a separate service', async () => {
  const user = userEvent.setup();
  renderApp();
  await user.click(screen.getByRole('button', { name: 'Book again with Sunita Devi' }));
  await pickFirstSlot(user);
  await user.click(screen.getByRole('button', { name: 'Continue' }));

  // Summary shows the saved checklist and the quantity carried over from the last booking.
  expect(screen.getByText('From last time')).toBeInTheDocument();
  expect(screen.getByText(/Hard-water stains on the shower glass need extra attention/)).toBeInTheDocument();
  expect(screen.getByText('₹549 × 2 · per bathroom')).toBeInTheDocument();

  await user.click(screen.getByRole('link', { name: /Service checklist/ }));
  expect(screen.getByText(/Prefilled from your last/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /Fittings and mirror descaling/ })).toHaveAttribute('aria-pressed', 'true');
  await user.click(screen.getByRole('button', { name: /Toilet and basin deep clean/ }));
  const box = screen.getByRole('textbox', { name: /Special instructions for/ });
  await user.clear(box);
  await user.type(box, 'Please also fix the leaking tap');
  expect(await screen.findByText(/isn’t part of Bathroom Deep Cleaning/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Add Tap & Leak Repair' }));
  expect(screen.getByText(/Added to this booking/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Save checklist' }));

  expect(loadState().cart!.items.map((i) => i.serviceId)).toEqual(['bathroom-deep-clean', 'tap-leak-repair']);
  await user.click(screen.getByRole('link', { name: /Choose a professional/ }));
  await user.click(screen.getByRole('button', { name: 'Choose Arjun Rao' }));
  await pickFirstSlot(user);
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  await user.click(screen.getByRole('button', { name: /Confirm 2 bookings/ }));
  expect(await screen.findByText('2 bookings confirmed')).toBeInTheDocument();

  const saved = loadState();
  const bath = saved.bookings.find((b) => b.status === 'upcoming' && b.serviceId === 'bathroom-deep-clean')!;
  expect(bath).toMatchObject({ quantity: 2, price: 1098 });
  expect(bath.checklist!.priorities).toEqual(['Fittings and mirror descaling', 'Toilet and basin deep clean']);
  expect(saved.checklistPrefs['bathroom-deep-clean']!.instructions).toBe('Please also fix the leaking tap');
  expect(readEvents().map((e) => e.name)).toEqual(expect.arrayContaining(['checklist_prefilled', 'checklist_opened', 'out_of_scope_suggested', 'out_of_scope_service_added', 'checklist_saved', 'rebooking_completed']));

  // Booking details show the confirmed requirements.
  await user.click(screen.getByRole('link', { name: /View details for Bathroom Deep Cleaning/ }));
  expect(screen.getByRole('heading', { name: 'Your checklist' })).toBeInTheDocument();
  expect(screen.getByText('“Please also fix the leaking tap”')).toBeInTheDocument();
});

it('Planner: quantities, every requirement accounted for, add / remove / restore, one summary with a pro and slot per service', async () => {
  const user = userEvent.setup();
  renderApp('/assistant');
  await user.type(screen.getByLabelText('Describe what needs attention at home'), 'Service 2 ACs before summer, deep clean both bathrooms and paint the bedroom');
  await user.click(screen.getByRole('button', { name: 'Find services' }));
  expect(await screen.findByText('Catalogue match (offline mode)')).toBeInTheDocument();

  const reqs = screen.getByRole('region', { name: 'Your requirements' });
  expect(within(reqs).getByText('3 requirements found')).toBeInTheDocument();
  expect(within(reqs).getByText(/Painting is not in this demo catalogue/)).toBeInTheDocument();
  expect(screen.getByRole('group', { name: 'Quantity for AC Service (Foam-jet)' })).toHaveTextContent('2 ACs');
  expect(screen.getByRole('group', { name: 'Quantity for Bathroom Deep Cleaning' })).toHaveTextContent('2 bathrooms');
  await user.click(screen.getByRole('button', { name: 'Increase Bathroom Deep Cleaning quantity' }));
  expect(screen.getByRole('group', { name: 'Quantity for Bathroom Deep Cleaning' })).toHaveTextContent('3 bathrooms');

  // Removing keeps the requirement listed; restoring brings it back.
  const list = screen.getByRole('list', { name: 'Recommended services' });
  await user.click(within(within(list).getByText('AC Service (Foam-jet)').closest('li')!).getByRole('button', { name: /Remove/ }));
  expect(within(reqs).getByText(/removed AC Service/)).toBeInTheDocument();
  await user.click(within(reqs).getByRole('button', { name: /Restore/ }));

  await user.click(screen.getByRole('button', { name: /Add a service from the catalogue/ }));
  await user.click(within(screen.getByRole('dialog', { name: 'Add a service' })).getByRole('button', { name: /Sofa Cleaning/ }));
  expect(within(list).getAllByRole('checkbox')).toHaveLength(3);
  await user.click(screen.getByRole('button', { name: 'Continue with 3 services' }));

  // Consolidated summary: per-service lines, total, and the requirement we could not plan.
  const summary = screen.getByRole('region', { name: 'Price summary' });
  expect(within(summary).getByText('₹3,444')).toBeInTheDocument(); // 2 × 599 + 3 × 549 + 599
  expect(within(screen.getByRole('region', { name: 'Not in this booking' })).getByText(/paint the bedroom/i)).toBeInTheDocument();

  const proFor: Record<string, string> = { 'ac-service': 'Vikram Shetty', 'bathroom-deep-clean': 'Kavya Reddy', 'sofa-cleaning': 'Mohammed Irfan' };
  for (let i = 0; i < 3; i++) {
    const next = loadState().cart!.items.find((it) => !it.proId)!;
    await user.click(screen.getAllByRole('link', { name: /Choose a professional/ })[0]!);
    await user.click(screen.getByRole('button', { name: `Choose ${proFor[next.serviceId]}` }));
    await pickFirstSlot(user);
    await user.click(screen.getByRole('button', { name: 'Continue' }));
  }
  await user.click(screen.getByRole('button', { name: /Confirm 3 bookings · ₹3,444/ }));
  expect(await screen.findByText('3 bookings confirmed')).toBeInTheDocument();

  const ai = Object.fromEntries(loadState().bookings.filter((b) => b.source === 'ai').map((b) => [b.serviceId, [b.quantity, b.price]]));
  expect(ai).toEqual({ 'ac-service': [2, 1198], 'bathroom-deep-clean': [3, 1647], 'sofa-cleaning': [1, 599] });
  expect(readEvents().map((e) => e.name)).toEqual(expect.arrayContaining(['recommendation_quantity_changed', 'recommendation_removed', 'recommendation_added', 'multi_service_booking_started']));
});
