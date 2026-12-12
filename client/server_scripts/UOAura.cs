// UOAura: wearable item whose look is the animated spiral aura made by UO_Model3D (pipeline/uo_aura.py, installed with pipeline/uo_client_install.py).
// ServUO / RunUO. Put the file under Scripts/Items/, restart the server. Create it in game with: [add UOAura
// The client needs the patched files (anim2, Bodyconv.def, mobtypes.txt, tiledata.mul, art, gumps) and the SERVER needs the same tiledata.mul
// (the server reads it from its client data path), otherwise it does not know tile 0xADE9.
using System;
using Server;

namespace Server.Items
{
    public class UOAura : Item
    {
        public const int TileId = 0xADE9;                  // = 44521, uo_client_install.py --tile
        public const Layer WornLayer = Layer.TwoHanded;     // = uo_client_install.py --layer 2: drawn on top of everything in 7 of 8 directions.
                                                            // It excludes a shield and a two-handed weapon. Layer.Cloak (20) is on top only with the back to the camera.

        [Constructable]
        public UOAura() : base(TileId)
        {
            Name = "Aura";
            Layer = WornLayer;
            Weight = 1.0;
            LootType = LootType.Blessed;                    // does not drop on death
        }

        public UOAura(Serial serial) : base(serial) { }

        // double click: put on / take off (dragging onto the paperdoll works as well)
        public override void OnDoubleClick(Mobile from)
        {
            if (Parent == from)
            {
                from.AddToBackpack(this);
                return;
            }

            if (!IsChildOf(from.Backpack))
            {
                from.SendLocalizedMessage(1042001);         // That must be in your pack for you to use it.
                return;
            }

            Item worn = from.FindItemOnLayer(WornLayer);
            if (worn != null)
            {
                from.SendMessage("Something is already worn there (a shield or a two-handed weapon).");
                return;
            }

            from.EquipItem(this);
        }

        public override void Serialize(GenericWriter writer)
        {
            base.Serialize(writer);
            writer.Write((int)0); // version
        }

        public override void Deserialize(GenericReader reader)
        {
            base.Deserialize(reader);
            int version = reader.ReadInt();
        }
    }
}
