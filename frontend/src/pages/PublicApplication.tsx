import { Smartphone, BookOpen, Bell, WifiOff, Download, Share } from 'lucide-react'
import { QRCodeSVG } from 'qrcode.react'
import { usePwaInstall } from '../hooks/usePwaInstall'

const FEATURES = [
  { icon: BookOpen, title: 'Catalogue', desc: 'Recherchez et consultez les collections depuis votre téléphone' },
  { icon: Bell, title: 'Mon compte', desc: 'Suivez vos prêts, prolongez, réservez et choisissez vos notifications' },
  { icon: WifiOff, title: 'Agenda sans connexion', desc: "L'agenda déjà consulté reste lisible sans réseau. Le catalogue et le compte demandent une connexion." },
]

export default function PublicApplication() {
  const { canInstall, isInstalled, isIos, promptInstall } = usePwaInstall()
  const url = window.location.origin + '/application'
  const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent)

  return (
    <div className="max-w-2xl mx-auto px-4 py-12 space-y-12">
      {/* Hero */}
      <div className="text-center">
        <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-primary/10 mb-6">
          <Smartphone size={28} className="text-primary" />
        </div>
        <h1 className="text-2xl font-bold text-gray-900">L'application mobile</h1>
        <p className="text-gray-500 mt-2 max-w-md mx-auto">
          Installez l'application sur votre téléphone pour accéder au catalogue
          et gérer votre compte lecteur en toute simplicité.
        </p>
      </div>

      {/* Features */}
      <div className="grid sm:grid-cols-3 gap-6">
        {FEATURES.map(f => (
          <div key={f.title} className="text-center">
            <div className="inline-flex items-center justify-center w-10 h-10 rounded-xl bg-primary/10 mb-3">
              <f.icon size={18} className="text-primary" />
            </div>
            <h3 className="text-sm font-semibold text-gray-900">{f.title}</h3>
            <p className="text-xs text-gray-500 mt-1">{f.desc}</p>
          </div>
        ))}
      </div>

      {/* Install */}
      <div className="bg-white rounded-2xl border border-gray-100 p-6 space-y-6">
        {isInstalled ? (
          <div className="text-center py-4">
            <div className="text-green-600 text-sm font-medium">L'application est installée sur cet appareil</div>
          </div>
        ) : (
          <div className="space-y-4">
            {canInstall && (
              <div className="text-center">
                <button onClick={promptInstall}
                  className="inline-flex items-center gap-2 bg-primary text-white px-6 py-3 rounded-xl text-sm font-medium hover:bg-primary/90 transition-colors shadow-lg">
                  <Download size={16} /> Installer l'application
                </button>
              </div>
            )}

            {isIos && (
              <div className="space-y-3">
                <h3 className="text-sm font-semibold text-gray-900 text-center">Sur iPhone / iPad</h3>
                <ol className="text-sm text-gray-600 space-y-2 max-w-sm mx-auto">
                  <li className="flex items-start gap-2">
                    <span className="shrink-0 w-5 h-5 rounded-full bg-primary/10 text-primary text-xs font-bold flex items-center justify-center">1</span>
                    <span>Ouvrez cette page dans <strong>Safari</strong></span>
                  </li>
                  <li className="flex items-start gap-2">
                    <span className="shrink-0 w-5 h-5 rounded-full bg-primary/10 text-primary text-xs font-bold flex items-center justify-center">2</span>
                    <span>Appuyez sur <Share size={14} className="inline text-primary" /> <strong>Partager</strong></span>
                  </li>
                  <li className="flex items-start gap-2">
                    <span className="shrink-0 w-5 h-5 rounded-full bg-primary/10 text-primary text-xs font-bold flex items-center justify-center">3</span>
                    <span>Appuyez sur <strong>Sur l'écran d'accueil</strong></span>
                  </li>
                </ol>
              </div>
            )}

            {!canInstall && !isIos && isMobile && (
              <div className="text-center space-y-2">
                <h3 className="text-sm font-semibold text-gray-900">Sur Android</h3>
                <ol className="text-sm text-gray-600 space-y-2 max-w-sm mx-auto text-left">
                  <li className="flex items-start gap-2">
                    <span className="shrink-0 w-5 h-5 rounded-full bg-primary/10 text-primary text-xs font-bold flex items-center justify-center">1</span>
                    <span>Ouvrez le menu <strong>⋮</strong> de Chrome</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <span className="shrink-0 w-5 h-5 rounded-full bg-primary/10 text-primary text-xs font-bold flex items-center justify-center">2</span>
                    <span>Appuyez sur <strong>Installer l'application</strong> ou <strong>Ajouter à l'écran d'accueil</strong></span>
                  </li>
                </ol>
              </div>
            )}

            {!isMobile && !canInstall && (
              <div className="text-center">
                <p className="text-sm text-gray-500">
                  Ouvrez cette page sur votre téléphone pour installer l'application, ou utilisez le bouton <strong>Installer</strong> dans la barre d'adresse de Chrome.
                </p>
              </div>
            )}
          </div>
        )}

        {/* QR Code : desktop only */}
        {!isInstalled && !isMobile && (
          <div className="text-center pt-4 border-t border-gray-100">
            <p className="text-xs text-gray-400 mb-3">Scannez ce QR code depuis votre téléphone</p>
            <QRCodeSVG value={url} size={140} className="mx-auto" title="Code QR menant à la page d'installation de l'application" />
          </div>
        )}
      </div>
    </div>
  )
}
