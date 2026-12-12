import { Link } from 'react-router-dom';
import { AlertTriangle } from 'lucide-react';
import { Notice, PageHeader, Section } from '../components/ui';

function List({ items }: { items: string[] }) {
  return <ul className="list-disc space-y-1.5 pl-5 text-sm text-neutral-700">{items.map((i) => <li key={i}>{i}</li>)}</ul>;
}

export function AboutPage() {
  return (
    <div className="animate-in pb-8">
      <PageHeader title="About this MVP" />
      <div className="px-4 pt-4">
        <Notice tone="amber" icon={AlertTriangle}>
          <p className="font-semibold">Unofficial product concept</p>
          <p>A NextLeap Product Management graduation project. It is not built, endorsed or operated by Urban Company. Every customer, professional, price, rating and slot here is simulated demo data.</p>
        </Notice>
        <p className="mt-4 text-[15px]">
          <span className="font-semibold">My Home</span> explores one idea: <em>book someone you already trust for familiar needs; describe your problem to discover services for unfamiliar needs.</em>
        </p>
      </div>

      <Section title="Business metric">
        <p className="text-sm text-neutral-700">Share of eligible customers who complete another <strong>qualifying</strong> booking within <strong>90 days</strong> of their anchor booking.</p>
        <div className="mt-3"><List items={[
          'Anchor booking: a completed, standard booking. InstaHelp bookings are not anchors.',
          'Qualifying repeat: a new standard booking that is not cancelled. Redos, warranty claims and refunded bookings do not count.',
          'Booking confirmation is not completion; a booking only counts once the service is completed.',
        ]} /></div>
      </Section>

      <Section title="Target segment">
        <p className="text-sm text-neutral-700">Customers who had a satisfactory previous service and later have another genuine household service need.</p>
      </Section>

      <Section title="Problem hypotheses (not yet validated)">
        <List items={[
          'H1 · Customers may prefer familiar professionals and find it hard to rebook them.',
          'H2 · Customers may not know which service category or package matches their household problem.',
          'H3 · Customers may not associate the platform with all of their household service needs.',
        ]} />
      </Section>

      <Section title="What the MVP changes">
        <List items={[
          'Smart rebooking: an enhancement to existing rebooking — trusted professionals, their real next slot, and honest handling when they are unavailable (never silently swapped).',
          'Home assistant: describe several problems in plain words; get catalogue services, clarifying questions and safety guidance. Nothing is booked automatically.',
        ]} />
      </Section>

      <Section title="Product outcomes we would measure">
        <List items={[
          'Higher preferred-professional rebooking conversion.',
          'Less effort to discover the right service.',
          'Higher appropriate discovery-to-booking conversion.',
          'More same-category and cross-category repeat bookings.',
        ]} />
        <p className="mt-3 text-sm"><Link to="/metrics" className="font-semibold text-brand-600">See the live product metrics from this demo →</Link></p>
      </Section>

      <Section title="Constraints respected">
        <List items={[
          'No discounts, coupons, memberships or subscription plans.',
          'No pricing changes; prices shown are fixed demo prices.',
          'No changes to professional earnings, schedules or allocation policies.',
          'No artificial demand or automatic bookings; AI suggestions need explicit confirmation.',
        ]} />
      </Section>

      <div id="limitations" className="scroll-mt-14">
        <Section title="Product research & limitations">
          <List items={[
            'Earlier phases of this project reviewed publicly available customer reviews to form hypotheses. Those are indicative signals, not validated findings.',
            'No customer interviews, surveys or experiments are reported here, and no retention improvement is claimed.',
            'The metrics page measures interactions inside this prototype only. Real 90-day repeat impact needs longitudinal transaction data and a controlled experiment.',
            'Availability, professionals and prices are simulated and do not reflect real supply.',
            'Professional photos are generic placeholder portraits (randomuser.me) and do not depict the named professionals.',
          ]} />
        </Section>
      </div>
    </div>
  );
}
