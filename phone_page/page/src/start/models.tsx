import { type SizesShown, speechModelsShown } from "../core/speech_models";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import { FOLDS } from "../look/motion";
import { SpeechModelsIcon } from "../parts/icons";
import { Choice } from "../parts/parts";
import { RowSays, Rows } from "../parts/rows";
import { usePage } from "../world/page_given";
import "./models.css";

export function Models({ open }: { readonly open: boolean }) {
  const { page } = usePage();
  const [shown] = useKeptUntilGone(speechModelsShown(page));
  if (shown === null) {
    return null;
  }
  return (
    <Rows
      open={open ? "models" : null}
      folds={FOLDS}
      cards={[
        [
          {
            name: "models",
            icon: <SpeechModelsIcon />,
            label: "Models",
            danger: false,
            end: shown.named,
            opens: (
              <RowSays line="Smaller models start faster. Bigger ones need a bigger graphics card." note={null}>
                {shown.kinds.map((of) => (
                  <Sizes key={of.kind} of={of} />
                ))}
                <p className="quiet-line" role="status">
                  {shown.price}
                </p>
              </RowSays>
            ),
            tapped: { kind: "panel_tapped", opens: "models" },
          },
        ],
      ]}
    />
  );
}

function Sizes({ of: { kind, name, sizes } }: { readonly of: SizesShown }) {
  const { happened } = usePage();
  return (
    <fieldset className="sizes" aria-label={name}>
      <span className="sizes-name">{name}</span>
      {sizes.map((each) => (
        <Choice
          key={each.size}
          madeName={false}
          is={each.chosen ? "chosen" : "another"}
          onClick={() => happened({ kind: "model_size_chosen", of: kind, size: each.size })}
        >
          {each.size}
        </Choice>
      ))}
    </fieldset>
  );
}
