import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

const createQueen = vi.fn();
const refresh = vi.fn();
const onClose = vi.fn();
const onCreated = vi.fn();

vi.mock("@/api/queens", () => ({
  queensApi: {
    createQueen: (body: unknown) => createQueen(body),
  },
}));
vi.mock("@/context/ColonyContext", () => ({
  useColony: () => ({ refresh }),
}));

import NewQueenDialog from "./NewQueenDialog";

function renderDialog() {
  return render(
    <MemoryRouter>
      <NewQueenDialog onClose={onClose} onCreated={onCreated} />
    </MemoryRouter>,
  );
}

describe("NewQueenDialog", () => {
  beforeEach(() => {
    for (const f of [createQueen, refresh, onClose, onCreated]) f.mockReset();
    createQueen.mockResolvedValue({ queen: { id: "queen_new", name: "Ada", title: "Head of Archives" } });
  });

  it("creates a queen with name, title and persona", async () => {
    renderDialog();

    fireEvent.change(screen.getByPlaceholderText("e.g. Illustrator, Head of Archives"), { target: { value: "Head of Archives" } });
    fireEvent.change(screen.getByPlaceholderText("Who holds it"), { target: { value: "Ada" } });
    fireEvent.change(screen.getByPlaceholderText(/Voice, temperament/), { target: { value: "Quiet, precise." } });
    fireEvent.click(screen.getByText("Create"));

    await waitFor(() =>
      expect(createQueen).toHaveBeenCalledWith({
        name: "Ada",
        title: "Head of Archives",
        persona: "Quiet, precise.",
      }),
    );
    expect(refresh).toHaveBeenCalled();
    expect(onCreated).toHaveBeenCalled();
    expect(onClose).toHaveBeenCalled();
  });
});
