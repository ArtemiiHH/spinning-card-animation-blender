export default function Nav() {
  return (
    <header className="nav" data-sketch="button" data-fill="#F1F0EC" data-still>
      <a className="logo" href="#top" aria-label="Bluewire home">
        <svg viewBox="0 0 64 24" aria-hidden="true"><path d="M2 14c6-9 10 8 16 0s9-10 15-1 10 7 14-1 9-7 15-2" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" /></svg>
        Bluewire
      </a>
      <nav aria-label="Main">
        <a href="#product">Product</a><a href="#pricing">Pricing</a><a href="#developers">Developers</a><a href="#company">Company</a>
      </nav>
      <a className="signin" href="#signin">Sign in</a>
      <a className="btn btn-sun" href="#start" data-sketch="button">Get started</a>
    </header>
  );
}
