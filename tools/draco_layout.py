"""Micro Draco mesh placement and stock SPT asset references."""

MODEL_ORIGIN = (0.0, -0.280669, -0.06936)
GRIP = 'items/mods/pistol grips/pistolgrip_ak_izhmash_aks74_bakelit.bundle'
COVER = 'items/mods/recievers/reciever_aks74u_izhmash_aks74u_std.bundle'
HANDGUARD = 'items/mods/handguards/handguard_aks74u_izhmash_aks74u_std_wood.bundle'
MUZZLE = 'items/mods/muzzle/muzzle_ak74_izhmash_ak104_std_762x39.bundle'

# Origins are in Draco's source mesh frame. The stock children mount at these anchors.
ATTACHMENTS = {
    'pistol_grip': ('mod_pistol_grip', GRIP, (0.0, -.024, .03612)),
    'handguard': ('mod_handguard', HANDGUARD, (0.0, -.164175, .071275)),
    # Fit the rear lip of the stock long AK cover to the Draco's rear seat.
    'dust_cover': ('mod_reciever', COVER, (0.0, -.19818737, .107447)),
    # The mating shoulder and bore center, behind the bare barrel's front face.
    'muzzle': ('mod_muzzle', MUZZLE, (0.0, -.28054, .06865518)),
}
BARE_MUZZLE = (0.0, -.28611857, .06865518)
# The stock PMAG and AK-103 magazine have slightly different feed-lip shapes.
# Split the fore-aft difference between them at the Draco magwell.
MAGAZINE_SEAT_DELTA = (0.0, .00592, .00070)

# The front post tip and upper edge of the rear notch are both centered at z=.113.
SIGHT_HEIGHT = .113
REAR_SIGHT = (0.0, -.03909, SIGHT_HEIGHT)
FRONT_SIGHT = (0.0, -.27008, SIGHT_HEIGHT)
# The original ADS camera must be raised by the same distance the F8 offset lowered the viewmodel.
IRON_SIGHT_CAMERA_RISE = .007

AKSU = 'weapons/aks74u/client_assets.bundle'
MATERIALS = {
    'receiver': (AKSU, 2119937466157186025),
    'bolt': (AKSU, -3687365397888340281),
    'pistol_grip': (GRIP, -3158605406359374441),
    'handguard': (HANDGUARD, 3114289614157905796),
    'dust_cover': (COVER, 3732925216426680460),
    'gas_assembly': ('items/mods/gasblock/gas_block_aksu_izhmash_aksu_std.bundle', 7635338725250234439),
    'muzzle': ('items/mods/muzzle/muzzle_aks74u_izhmash_std_545x39.bundle', -4175112904015860571),
}
GOLD_FINISHES = frozenset(('receiver', 'gas_assembly', 'dust_cover', 'muzzle'))
GOLD_ATTACHMENTS = {
    'mg47': 'items/mods/pistol grips/pistolgrip_ak_kgb_mg47.bundle',
    'ak55': 'items/mods/magazines/mag_ak_izhmash_ak_std_55_762x39_30.bundle',
}


def gold_attachment_material(part, lod):
    return f'{part}_{lod}__{part}_{lod}__gold'

def offset(position):
    return tuple(a + b for a, b in zip(position, MODEL_ORIGIN))
