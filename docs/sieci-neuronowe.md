# Sieci neuronowe: od TensorFlow Playground do LLM, wektorów i embeddingów

Ten dokument tłumaczy podstawy sieci neuronowych na przykładzie [TensorFlow Playground](https://playground.tensorflow.org/), a potem pokazuje, jak te same elementy występują w modelach językowych (LLM) i modelach embeddingowych, których używamy w tym repo (`qwen2.5:1.5b`, `bge-m3`, zob. [modelfiles.md](modelfiles.md)).

Główna myśl: **sieć neuronowa zamienia dane na wektory, przekształca je warstwa po warstwie i na końcu zamienia wektor z powrotem na odpowiedź.** Playground pokazuje to na 2 liczbach wejściowych i 84 parametrach. LLM robi to samo na tysiącach wymiarów i miliardach parametrów.

## 1. Konfiguracja z ćwiczenia

[Otwórz konfigurację](https://playground.tensorflow.org/#activation=tanh&batchSize=10&dataset=spiral&regDataset=reg-plane&learningRate=0.03&regularizationRate=0&noise=0&networkShape=5,5,4&seed=0.42196&showTestData=false&discretize=false&percTrainData=50&x=true&y=true&xTimesY=false&xSquared=false&ySquared=false&cosX=false&sinX=true&cosY=false&sinY=true&collectStats=false&problem=classification&initZero=false&hideText=false)

Cały stan Playground siedzi w adresie URL (po `#`). Można go edytować ręcznie i wysyłać jako gotowe ćwiczenie.

| Parametr w URL | Wartość | Znaczenie |
|---|---|---|
| `problem` | `classification` | Klasyfikacja: każdy punkt jest niebieski albo pomarańczowy, sieć ma zgadnąć kolor. |
| `dataset` | `spiral` | Dwie splecione spirale. Najtrudniejszy z 4 zbiorów, bo granicy między klasami nie da się narysować prostą linią. |
| `x`, `y` | `true` | Wejścia X1, X2: współrzędne punktu. |
| `sinX`, `sinY` | `true` | Dodatkowe wejścia sin(X1), sin(X2), policzone ręcznie z X1, X2 (*feature engineering*). |
| `xSquared`, `ySquared`, `xTimesY`, `cosX`, `cosY` | `false` | Pozostałe gotowe cechy (X1², X2², X1·X2, cos), wyłączone. |
| `networkShape` | `5,5,4` | 3 warstwy ukryte: 5, 5 i 4 neurony. |
| `activation` | `tanh` | Funkcja aktywacji: wynik neuronu w zakresie −1…1. |
| `learningRate` | `0.03` | Wielkość kroku przy poprawianiu wag. |
| `batchSize` | `10` | Ile przykładów sieć ogląda, zanim raz poprawi wagi. |
| `percTrainData` | `50` | 50% punktów do treningu, 50% do testu. |
| `noise` | `0` | Brak szumu: punkty leżą idealnie na spiralach. |
| `regularizationRate` | `0` | Regularyzacja wyłączona (brak kary za duże wagi). |
| `initZero` | `false` | Wagi startowe losowe. Gdyby były zerowe, wszystkie neurony w warstwie uczyłyby się tego samego. |
| `seed` | `0.42196` | Ziarno losowania: ten sam zbiór danych i te same wagi startowe przy każdym otwarciu. |
| `showTestData`, `discretize` | `false` | Wyświetlanie: bez punktów testowych, tło z płynnym przejściem pewności zamiast twardej granicy. |
| `regDataset` | `reg-plane` | Zbiór dla regresji. Tutaj nieużywany, bo problem to klasyfikacja. |

### Jak czytać ekran

- **Kolory:** pomarańczowy = wartości ujemne, niebieski = dodatnie. Dotyczy punktów (klasa −1 / +1), wag (kolor linii) i wyjść neuronów.
- **Grubość linii** między neuronami = wielkość wagi. Po najechaniu na linię widać jej wartość, a po kliknięciu można ją zmienić.
- **Mały kwadrat w neuronie** pokazuje, co dany neuron „widzi” na całej płaszczyźnie: jak jego wyjście zależy od położenia punktu.
- **Duży wykres po prawej** to wyjście całej sieci: tło to przewidywanie w każdym miejscu, intensywność koloru to pewność.
- **Test loss / Training loss** i wykres liniowy: błąd na danych testowych i treningowych w kolejnych epokach.
- **Epoch:** licznik przejść przez cały zbiór treningowy.

Po kliknięciu ▶ sieć stopniowo „wygina” granicę, aż pokryje obie spirale. Dzięki cechom sin(X1), sin(X2) dzieje się to szybciej, bo sinus już na wejściu daje fale, które pasują do zawijającej się spirali.

## 2. Pojęcia: jak działa sieć neuronowa

### Neuron

Neuron dostaje liczby `x₁…xₙ`, mnoży każdą przez swoją **wagę** `wᵢ`, dodaje **bias** `b` i przepuszcza wynik przez **funkcję aktywacji** `f`:

```
wyjście = f(w₁·x₁ + w₂·x₂ + … + wₙ·xₙ + b)
```

Suma `w₁·x₁ + … + wₙ·xₙ` to **iloczyn skalarny** (dot product) wektora wejść i wektora wag. To samo działanie wróci przy attention i przy podobieństwie embeddingów.

### Funkcja aktywacji

Bez niej każda warstwa byłaby tylko mnożeniem przez macierz, a złożenie wielu takich mnożeń to dalej jedno mnożenie. Sieć umiałaby wtedy rysować wyłącznie proste granice, a spirali nie da się oddzielić prostą. Aktywacja (`tanh`, `ReLU`, `sigmoid`) dodaje „zgięcie”, dzięki któremu kolejne warstwy mogą budować coraz bardziej zakrzywione kształty.

W Playground: ustaw `activation=linear` i zobacz, że sieć nie potrafi nauczyć się spirali niezależnie od liczby warstw.

### Warstwy i reprezentacje

- **Warstwa wejściowa:** cechy (X1, X2, sin(X1), sin(X2)), czyli wektor 4 liczb.
- **Warstwy ukryte:** każda zamienia wektor na nowy wektor (tu: 4 → 5 → 5 → 4 liczby). Ten pośredni wektor to **reprezentacja** punktu: opis, który sieć sama wymyśliła, bo jest wygodny do rozwiązania zadania.
- **Warstwa wyjściowa:** jeden neuron, którego znak mówi „niebieski” albo „pomarańczowy”.

Kwadraty w neuronach pokazują, że pierwsza warstwa uczy się prostych kształtów (pasy, fale), a kolejne składają z nich coraz bardziej złożone.

### Parametry

Parametry to wszystkie wagi i biasy. W tej konfiguracji:

| Połączenie | Wagi | Biasy |
|---|---|---|
| 4 wejścia → 5 | 20 | 5 |
| 5 → 5 | 25 | 5 |
| 5 → 4 | 20 | 4 |
| 4 → 1 wyjście | 4 | 1 |
| **Razem** | **69** | **15** |

**84 parametry.** `qwen2.5:1.5b` ma ich ok. 1,5 mld, czyli ok. 18 mln razy więcej. „Rozmiar modelu” w nazwie (1.5b, 7b, 70b) to właśnie liczba parametrów.

### Uczenie

1. **Forward pass:** sieć liczy przewidywanie dla przykładu.
2. **Funkcja straty (loss):** liczba mówiąca, jak bardzo przewidywanie odbiega od prawdy. Playground używa błędu kwadratowego.
3. **Backpropagation:** dla każdego parametru liczymy gradient, czyli w którą stronę i jak mocno go zmienić, żeby strata spadła.
4. **Gradient descent:** przesuwamy każdy parametr o `learning rate × gradient` w stronę mniejszej straty.

| Pojęcie | Znaczenie | Co sprawdzić w Playground |
|---|---|---|
| **Learning rate** | Długość kroku. Za mały: uczenie trwa wieki. Za duży: strata skacze i nie maleje. | `learningRate=3` albo `10`: strata się nie stabilizuje. `0.001`: prawie nic się nie dzieje. |
| **Batch size** | Ile przykładów uśredniamy przed jednym krokiem. Mały batch = kroki szybkie, ale „rozedrgane”. | `batchSize=1` kontra `30`: zobacz wykres straty. |
| **Epoka** | Jedno przejście przez cały zbiór treningowy. | Licznik „Epoch”. |
| **Zbiór treningowy / testowy** | Uczymy się na treningowym, sprawdzamy na testowym, którego sieć nie widziała. | `showTestData=true`. |
| **Przeuczenie (overfitting)** | Strata treningowa maleje, testowa rośnie: sieć zapamiętuje punkty zamiast uczyć się kształtu. | `noise=50`, `percTrainData=10`, duża sieć, np. `networkShape=8,8,8,8`. |
| **Regularyzacja (L1/L2)** | Kara za duże wagi. Wygładza granicę i ogranicza przeuczenie. L1 dodatkowo zeruje zbędne wagi. | W tej samej konfiguracji ustaw `regularization=L2`, `regularizationRate=0.03`. |
| **Szum (noise)** | Punkty przesunięte losowo, częściowo na „cudzą” stronę. | `noise=25`. |

### Cechy ręczne a cechy wyuczone

Cechy sin(X1), sin(X2) to podpowiedź od człowieka. Spróbuj wyłączyć je (`sinX=false&sinY=false`) i zostawić tylko X1, X2: głębsza sieć nadal nauczy się spirali, ale wolniej, bo potrzebne „fale” musi zbudować sama w warstwach ukrytych.

To jest sedno głębokiego uczenia: **zamiast projektować cechy ręcznie, pozwalamy sieci nauczyć się reprezentacji.** LLM nie dostaje żadnych ręcznych cech języka (części mowy, składni). Dostaje tylko numery tokenów, a całą resztę wyucza w warstwach ukrytych.

### Ćwiczenia

1. Uruchom konfigurację z linku i obserwuj kwadraty w neuronach kolejnych warstw.
2. Ustaw `networkShape=` (pusty, bez warstw ukrytych): sieć to wtedy jeden neuron, czyli prosta granica. Spirala nie wychodzi.
3. Wyłącz sin(X1), sin(X2). Ile warstw i neuronów potrzeba, żeby spirala wyszła z samych X1, X2?
4. Zmień `learningRate` na `3`, potem na `0.001`.
5. Wywołaj przeuczenie (tabela wyżej), a potem napraw je regularyzacją L2.
6. Zmień `activation` na `relu`: granica staje się „kanciasta”, bo ReLU składa kształty z odcinków prostych.

## 3. Wektory

**Wektor** to lista liczb. Każda liczba to jeden wymiar.

- W Playground punkt to wektor 2D `[X1, X2]`, a po dodaniu cech 4D: `[X1, X2, sin(X1), sin(X2)]`.
- Wyjście każdej warstwy ukrytej to też wektor: 5D, 5D, 4D.
- Wagi warstwy to **macierz**: warstwa 5 → 5 ma macierz 5×5 plus wektor 5 biasów.

Warstwa sieci = „pomnóż wektor przez macierz, dodaj bias, przepuść przez aktywację”. Cała sieć to ciąg takich kroków. Karty graficzne są szybkie w AI właśnie dlatego, że mnożą macierze równolegle.

Wektory można porównywać geometrycznie. Dwa wektory wskazujące w podobnym kierunku oznaczają podobne rzeczy (w sensie, którego nauczyła się sieć). Najczęstsza miara to **podobieństwo kosinusowe**:

```
cos(a, b) = (a · b) / (|a| · |b|)      wynik od −1 (przeciwne) przez 0 (niezwiązane) do 1 (ten sam kierunek)
```

To znormalizowany iloczyn skalarny, czyli to samo działanie co w neuronie.

## 4. Embeddingi

**Embedding** to wektor, który reprezentuje coś niebędącego liczbą (słowo, token, zdanie, obraz) tak, że **podobne znaczenia leżą blisko siebie w przestrzeni**.

### Embeddingi tokenów w LLM

LLM nie czyta liter. Najpierw **tokenizer** tnie tekst na tokeny (kawałki słów) i zamienia je na numery. Potem każdy numer jest zamieniany na wektor z **tablicy embeddingów**:

```
"Kot śpi"  →  tokeny [Kot][ śpi]  →  numery [42071, 18823]  →  wiersze tablicy embeddingów  →  2 wektory po 1536 liczb
```

- Tablica embeddingów to zwykła macierz parametrów: `liczba tokenów w słowniku × wymiar`. W `qwen2.5:1.5b` to ok. 152 tys. × 1536, czyli ok. 230 mln parametrów, ok. 15% całego modelu.
- Te wektory nie są zaprojektowane ręcznie. Są uczone tak samo jak wagi w Playground: gradientem, żeby model lepiej przewidywał następny token.
- Po treningu słowa użyte w podobnych kontekstach mają podobne wektory. Kierunki w przestrzeni nabierają znaczenia (klasyczny przykład: `król − mężczyzna + kobieta ≈ królowa`).

(Numery tokenów w przykładzie są poglądowe.)

### Embeddingi kontekstowe

Wektor z tablicy jest taki sam dla „zamek” w „zamek w drzwiach” i „zamek na wzgórzu”. Kolejne warstwy LLM mieszają go z wektorami sąsiednich tokenów, więc po kilku warstwach wektor tokenu „zamek” zależy już od kontekstu. To odpowiednik warstw ukrytych w Playground: kolejne, coraz bardziej przetworzone reprezentacje.

### Modele embeddingowe (np. `bge-m3`)

Model embeddingowy to sieć podobna do LLM, ale wytrenowana do innego celu: zamienia **cały fragment tekstu na jeden wektor** (w `bge-m3`: 1024 liczby), tak żeby fragmenty o podobnym znaczeniu miały podobne wektory, nawet gdy używają innych słów lub innego języka.

```bash
curl http://localhost:11434/api/embed -d '{"model": "embed", "input": ["Jak zresetować hasło?", "Procedura odzyskiwania dostępu do konta"]}'
```

Oba zdania dostaną wektory o wysokim podobieństwie kosinusowym, choć nie mają wspólnych słów.

Na tym opiera się **RAG** (Retrieval-Augmented Generation):

1. Dokumenty dzielimy na fragmenty (chunki) i liczymy embedding każdego. Wektory trafiają do bazy wektorowej.
2. Pytanie użytkownika też zamieniamy na embedding.
3. Szukamy fragmentów o najbliższych wektorach (największe podobieństwo kosinusowe).
4. Znalezione fragmenty doklejamy do promptu LLM, który na ich podstawie odpowiada.

Dlaczego osobny model, a nie `qwen2.5`? Model czatowy jest trenowany do przewidywania następnego tokenu, a nie do tego, żeby podobne teksty miały podobne wektory. Szczegóły w [modelfiles-notatki.md](modelfiles-notatki.md).

## 5. LLM jako (bardzo duża) sieć neuronowa

```mermaid
flowchart LR
    T[Tekst] --> TOK[Tokenizer<br/>tekst → numery]
    TOK --> EMB[Tablica embeddingów<br/>numer → wektor]
    EMB --> L[N bloków transformera<br/>attention + MLP]
    L --> OUT[Warstwa wyjściowa<br/>wektor → wynik dla każdego tokenu słownika]
    OUT --> SM[Softmax + losowanie<br/>temperature, top_p]
    SM --> NT[Następny token]
    NT -. dopisany do tekstu .-> TOK
```

Każdy blok transformera ma dwie części:

- **Attention (uwaga):** każdy token sprawdza, które wcześniejsze tokeny są dla niego ważne, i dobiera z nich informację. „Ważność” liczona jest znowu iloczynem skalarnym wektorów (zapytania jednego tokenu i klucza drugiego). To jedyne miejsce, w którym tokeny wymieniają się informacją.
- **MLP (feed-forward):** zwykła sieć jak w Playground (warstwa → aktywacja → warstwa), stosowana do każdego tokenu osobno. Tu jest większość parametrów modelu.

Na końcu wektor ostatniego tokenu jest mnożony przez macierz wyjściową, co daje jedną liczbę (**logit**) dla każdego tokenu w słowniku. **Softmax** zamienia logity na prawdopodobieństwa, a parametry `temperature`, `top_p`, `top_k` decydują, jak z nich losujemy. Wybrany token jest dopisywany do tekstu i cała procedura się powtarza, token po tokenie.

### Playground a LLM

| Playground | LLM (np. `qwen2.5:1.5b`) |
|---|---|
| Wejście: punkt `[X1, X2]` | Wejście: ciąg tokenów, każdy zamieniony na wektor 1536D |
| Cechy ręczne: sin(X1), X1² … | Brak ręcznych cech, wszystko wyuczone |
| 3 warstwy ukryte, 4–5 neuronów | 28 bloków transformera, wektory 1536D (w MLP 8960D) |
| 84 parametry | ok. 1,5 mld parametrów |
| Aktywacja tanh | Aktywacja SiLU (gładki wariant ReLU) w MLP |
| Wyjście: 1 liczba (klasa) | Wyjście: ok. 152 tys. logitów, po jednym na token słownika |
| Strata: błąd kwadratowy względem koloru | Strata: entropia krzyżowa względem prawdziwego następnego tokenu |
| Dane: kilkaset punktów | Dane: biliony tokenów tekstu |
| Trening w przeglądarce w sekundy | Trening na tysiącach GPU tygodniami |
| Uczenie po kliknięciu ▶ | My **nie trenujemy**: Ollama tylko uruchamia gotowe wagi (*inferencja*) |

Zasada działania jest ta sama: mnożenie wektorów przez macierze, nieliniowe aktywacje, wagi dobrane gradientem tak, żeby zmniejszyć stratę.

## 6. Co z tego wynika przy lokalnych modelach

- **Pamięć ≈ liczba parametrów × bajty na parametr.** 1,5 mld × 2 bajty (FP16) ≈ 3 GB. Do tego dochodzi pamięć na kontekst (`num_ctx`), która rośnie z długością rozmowy.
- **Kwantyzacja** zapisuje każdą wagę mniejszą liczbą bitów (np. 4 zamiast 16). Model `qwen2.5:1.5b` w Ollamie (Q4) zajmuje ok. 1 GB. Wagi są mniej dokładne, ale sieć zwykle to toleruje. To jak lekkie zaokrąglenie grubości linii w Playground: granica prawie się nie zmienia.
- **Większy model = więcej parametrów = więcej miejsca na reprezentacje,** ale też więcej pamięci i wolniejsza generacja. Każdy token wymaga przejścia przez wszystkie warstwy.
- **Modelfile niczego nie trenuje.** `PARAMETER`, `SYSTEM` i `MESSAGE` zmieniają tylko wejście i sposób losowania, a wagi zostają te same. Zmiana wag to fine-tuning, a w Modelfile można co najwyżej dołączyć gotowy adapter (`ADAPTER`).

## Źródła

- [TensorFlow Playground](https://playground.tensorflow.org/), kod: [github.com/tensorflow/playground](https://github.com/tensorflow/playground)
- Michael Nielsen, [Neural Networks and Deep Learning](http://neuralnetworksanddeeplearning.com/): przystępne wprowadzenie
- Goodfellow, Bengio, Courville, [Deep Learning](https://www.deeplearningbook.org/): podręcznik techniczny
