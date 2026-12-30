<!-- Adaugă o ancoră la începutul paginii -->
<a name="top"></a>
# Întrebări frecvente
- [Cum să adaug integrarea în Home Assistant?](#cum-să-adaug-integrarea-în-home-assistant)
- [Observ în loguri "Am primit 401". De ce?](#observ-în-loguri-am-primit-401-de-ce)
- [De ce primesc o eroare 500 (Internal Server Error)?](#de-ce-primesc-o-eroare-500-internal-server-error)
- [Indexul este necunoscut. De ce?](#indexul-este-necunoscut-de-ce)


## Cum să adaug integrarea în Home Assistant?

Pentru a reveni la începutul paginii, [apăsați aici](#top).


**Răspuns:**  
HACS (Home Assistant Community Store) permite instalarea și gestionarea integrărilor, temelor și modulelor personalizate create de comunitate. Urmează pașii de mai jos pentru a adăuga un repository extern în HACS și pentru a instala o integrare:

  - **1.	Asigură-te că HACS este instalat**
      - Verifică dacă HACS este deja instalat în Home Assistant.
      - Navighează la **Setări** > **Dispozitive și servicii** > **Integrări** și caută "HACS".
      - Dacă nu este instalat, urmează ghidul oficial de instalare pentru HACS: [HACS Installation Guide](https://hacs.xyz/docs/use).
   
  - **2. Găsește repository-ul extern**
      - Accesează pagina GitHub a integrării pe care vrei să o adaugi. De exemplu, repository-ul ar putea arăta astfel:  
  `https://github.com/autorul-integarii/nume-integrare`.

  - **3. Adaugă repository-ul în HACS**
      - În Home Assistant, mergi la **HACS** din bara laterală.
      - Apasă pe butonul cu **cele trei puncte** din colțul din dreapta sus și selectează **Repositories**.
      - În secțiunea "Custom repositories", introdu URL-ul repository-ului extern (de exemplu, `https://github.com/autorul-integarii/nume-integrare`).
      - Selectează tipul de repository:
        - **Integration** pentru integrări.
        - **Plugin** pentru module front-end.
        - **Theme** pentru teme.
      - Apasă pe **Add** pentru a adăuga repository-ul.

  - **4. Instalează integrarea**
      - După ce repository-ul a fost adăugat, mergi la **HACS** > **Integrations**.
      - Caută numele integrării pe care tocmai ai adăugat-o.
      - Apasă pe integrare și selectează **Download** sau **Install**.
      - După instalare, Home Assistant îți poate solicita să repornești sistemul. Urmează instrucțiunile pentru a finaliza configurarea.

  - **5. Configurează integrarea**
      - După repornire, mergi la **Setări** > **Dispozitive și servicii** > **Adaugă integrare**.
      - Caută numele integrării instalate și urmează pașii de configurare specifici.

> **Notă:** 
> Asigură-te că Home Assistant și HACS sunt actualizate la cea mai recentă versiune pentru a evita erorile de compatibilitate.

---

## Observ în loguri "Am primit 401". De ce?

Pentru a reveni la începutul paginii, [apăsați aici](#top).


**Răspuns:**  
Mesajul apărea până la versiunea 3.1.0: sesiunea iHidro expiră în mai puțin de o oră, iar integrarea o refolosea la fiecare actualizare. De la versiunea 3.2.0 integrarea se autentifică la începutul fiecărei actualizări, deci mesajul nu mai apare.

---

## De ce primesc o eroare 500 (Internal Server Error)?

Pentru a reveni la începutul paginii, [apăsați aici](#top).


**Răspuns:**  
O eroare 500 (Internal Server Error) indică faptul că serverul Hidroelectrica întâmpină o problemă internă atunci când încearcă să proceseze o cerere. Aceasta este o problemă care apare **pe partea serverului** și nu are legătură cu modul în care cererea a fost trimisă de integrare.

### O analogie simplă:
Este ca și cum încercați să sunați pe cineva, dar rețeaua telefonică e căzută. Telefonul dumneavoastră funcționează perfect, dar problema este la operatorul rețelei.

### Ce se întâmplă în acest caz?
1. Integrarea Home Assistant trimite o cerere validă către serverul Hidroelectrica.
2. Serverul Hidroelectrica întâmpină o problemă internă și nu poate procesa cererea.
3. Serverul răspunde cu o eroare 500, iar integrarea doar raportează acest răspuns.

### Ce pot face?
Din păcate, eroarea 500 este o problemă pe care doar echipa care administrează serverele Hidroelectrica o poate rezolva. Integrarea Home Assistant funcționează corect și nu este cauza acestei probleme.

---

## Indexul este necunoscut. De ce?

Pentru a reveni la începutul paginii, [apăsați aici](#top).


**Răspuns:**  
Senzorul `Index curent` afișează cea mai recentă citire din istoricul contorului trimis de iHidro. Dacă serverul nu trimite niciun punct de livrare sau nicio citire pentru cont, starea este `unknown`. Valoarea se schimbă doar când apare o citire nouă, de obicei o dată pe lună.
