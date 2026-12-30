import SwiftUI

struct SearchView: View {
    @Environment(Session.self) private var session
    @State private var text = ""

    private var query: String { text.trimmingCharacters(in: .whitespacesAndNewlines) }

    var body: some View {
        Group {
            if query.isEmpty {
                subjects
            } else {
                BookListView(list: BookList(title: query, filter: ["q": query]), showsTitle: false)
            }
        }
        .background(Color.page)
        .navigationTitle("جستجو")
        .searchable(text: $text, placement: .navigationBarDrawer(displayMode: .always), prompt: "نام کتاب یا نویسنده")
        .autocorrectionDisabled()
    }

    private var subjects: some View {
        Loading {
            try await session.server.get("home") as Home
        } content: { home in
            ScrollView {
                VStack(alignment: .leading, spacing: 28) {
                    VStack(alignment: .leading, spacing: 12) {
                        SectionTitle(title: "دسته‌ها")
                        if let groups = home.groups, groups.count > 1 {
                            ForEach(groups) { group in
                                Text(group.name).font(.headline).foregroundStyle(Color.ink).padding(.horizontal).padding(.top, 8)
                                    .accessibilityAddTraits(.isHeader)
                                grid(group.categories)
                            }
                        } else {
                            grid(home.categories)
                        }
                    }
                    if !home.topics.isEmpty {
                        VStack(alignment: .leading, spacing: 12) {
                            SectionTitle(title: "موضوع‌ها")
                            Flow(spacing: 10) {
                                ForEach(home.topics) { item in
                                    NavigationLink(value: Route.books(.topic(item))) { Chip(title: item.name) }.buttonStyle(.plain)
                                }
                            }
                            .padding(.horizontal)
                        }
                    }
                }
                .padding(.vertical)
            }
        }
    }

    private func grid(_ categories: [Category]) -> some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 158), spacing: 12)], spacing: 12) {
            ForEach(categories) { item in
                NavigationLink(value: Route.books(.category(item))) {
                    Label(item.name, systemImage: item.symbol)
                        .font(.subheadline.weight(.medium))
                        .lineLimit(2)
                        .multilineTextAlignment(.leading)
                        .padding(.horizontal, 14)
                        .frame(maxWidth: .infinity, minHeight: 60, alignment: .leading)
                        .background(Color.card, in: .rect(cornerRadius: 14))
                }
                .buttonStyle(.plain)
                .hoverEffect()
            }
        }
        .padding(.horizontal)
    }
}

/// Collections whose name matches a search, above the books.
struct FoundCollections: View {
    let items: [BookSet]

    var body: some View {
        if !items.isEmpty {
            VStack(alignment: .leading, spacing: 12) {
                SectionTitle(title: "مجموعه‌ها")
                ScrollView(.horizontal) {
                    LazyHStack(alignment: .top, spacing: 18) {
                        ForEach(items) { item in
                            NavigationLink(value: Route.collection(item)) { CollectionCard(item: item).frame(width: 160) }.buttonStyle(.plain)
                        }
                    }
                    .padding(.horizontal)
                }
                .scrollIndicators(.hidden)
            }
        }
    }
}

struct Chip: View {
    let title: String
    var isOn = false

    var body: some View {
        Text(title)
            .font(.subheadline)
            .padding(.horizontal, 14)
            .frame(minHeight: 44)
            .foregroundStyle(isOn ? Color.navy : .primary)
            .background(isOn ? Color.leaf : Color.card, in: .capsule)
    }
}

/// Lays children in lines, like words in a paragraph.
struct Flow: Layout {
    var spacing: CGFloat = 8

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let lines = place(subviews, in: proposal.width ?? .infinity)
        return CGSize(width: proposal.width ?? lines.width, height: lines.height)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (view, point) in zip(subviews, place(subviews, in: bounds.width).points) {
            view.place(at: CGPoint(x: bounds.minX + point.x, y: bounds.minY + point.y), proposal: ProposedViewSize(width: bounds.width, height: nil))
        }
    }

    private func place(_ subviews: Subviews, in width: CGFloat) -> (points: [CGPoint], width: CGFloat, height: CGFloat) {
        var points: [CGPoint] = [], x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0, widest: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(ProposedViewSize(width: width, height: nil))
            if x > 0, x + size.width > width { (x, y, line) = (0, y + line + spacing, 0) }
            points.append(CGPoint(x: x, y: y))
            x += size.width + spacing
            line = max(line, size.height)
            widest = max(widest, x - spacing)
        }
        return (points, widest, y + line)
    }
}
