import FooterGame from './FooterGame.jsx';

const COLS = {
  Product: ['Payments', 'Payouts', 'Fraud checks', 'Checkout'],
  Developers: ['Docs', 'API reference', 'Status', 'Changelog'],
  Company: ['About', 'Careers', 'Blog', 'Contact'],
  Legal: ['Privacy', 'Terms', 'Cookies'],
};

export default function Footer() {
  return (
    <footer id="company">
      <div className="cols">
        {Object.entries(COLS).map(([title, links]) => (
          <div key={title}><h4>{title}</h4>{links.map((l) => <a key={l} href="#">{l}</a>)}</div>
        ))}
      </div>
      <FooterGame />
      <p className="small">© Bluewire</p>
    </footer>
  );
}
