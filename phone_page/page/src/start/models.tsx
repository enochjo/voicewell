import type { CardsShown, SpeechModelsShown } from "../core/speech_models";
import { FOLDS } from "../look/motion";
import { SpeechModelsIcon } from "../parts/icons";
import { Rows, type TappableRow } from "../parts/rows";
import "./models.css";
import { SizeSwitch } from "./size_switch";

export function modelsRow({ kinds, cards }: SpeechModelsShown, listed: boolean): TappableRow<"models"> {
  return {
    name: "models",
    icon: <SpeechModelsIcon />,
    label: "Models",
    danger: false,
    end: "Meta Omnilingual",
    opens: (
      <>
        <div className="sizes">
          {kinds.map((of) => (
            <SizeSwitch key={of.kind} of={of} />
          ))}
        </div>
        {cards === null ? null : <Cards shown={cards} listed={listed} />}
      </>
    ),
    tapped: { kind: "panel_tapped", opens: "models" },
  };
}

function Cards({ shown: { counted, from, each }, listed }: { readonly shown: CardsShown; readonly listed: boolean }) {
  return (
    <>
      <hr className="hairline" />
      <Rows
        open={listed ? "cards" : null}
        folds={FOLDS}
        cards={[
          [
            {
              name: "cards",
              icon: null,
              label: counted,
              danger: false,
              end: from,
              opens: (
                <ul className="cards">
                  {each.map(({ name, memory_gb, hourly_price }) => (
                    <li key={`${name} ${memory_gb} ${hourly_price}`} className="card">
                      <span>{name}</span>
                      <span className="card-memory">{memory_gb} GB</span>
                      <span className="card-price">{hourly_price}</span>
                    </li>
                  ))}
                </ul>
              ),
              tapped: { kind: "cards_tapped" },
            },
          ],
        ]}
      />
      <p className="said-aloud" role="status">
        {counted}, {from}
      </p>
      <p className="quiet-line">The cheapest available card is used.</p>
    </>
  );
}
